// One chat state per conversation mode. focus is null for the general conversation.
export function sessionChat(focus = null) {
  return {session:state.session, focus, id:null, turns:[], cards:[], draft:"", artifact:"", fields:{},
    consent:false, operation:null, mode:null, status:null, busy:"", error:"", notice:"", report:null,
    reviewId:null, incidentId:null, showIncident:false, exposures:[], symptom:"", dismissed:new Set()};
}

export function isCurrent(chat) {
  return chat.session === state.session;
}

// A reply may repeat next_action as its first line; show it once, in the highlighted next-step box.
export function withoutNextAction(text, nextAction) {
  if (typeof text !== "string" || typeof nextAction !== "string" || !nextAction.trim()) return text;
  const trimmed = text.trimStart();
  return trimmed.startsWith(nextAction) ? trimmed.slice(nextAction.length).trimStart() : text;
}

export async function chatStatus(chat) {
  try {
    const status = await request("/api/chat/status");
    if (!status?.ai || !Array.isArray(status.locales) || !status.limits) throw new Error("Chat status is unavailable.");
    chat.mode = "connected";
    chat.status = status;
  } catch (error) {
    if ([404,405].includes(error.status)) chat.mode = "legacy";
    else throw error;
  }
}

// Restore this session's latest conversation (reload continuity). The server holds only redacted text.
export async function restoreConversation(chat) {
  const listing = await request("/api/chat/conversations");
  // Each mode restores its own latest conversation; older servers only return the latest one overall.
  const current = listing.by_focus ? listing.by_focus[chat.focus || "general"] :
    (listing.current && (listing.current.focus || null) === chat.focus ? listing.current : null);
  if (!isCurrent(chat) || !current || chat.id || chat.turns.length) return;
  chat.id = current.conversation_id;
  chat.expires = current.expires_at;
  chat.turns = current.turns.map(turn => ({question:turn.user_text,answer:turn,locale:turn.locale}));
  chat.cards = current.cards.filter(card => card.status === "pending");
  const saved = current.cards.filter(card => card.type === "create_incident" && card.status === "done").at(-1);
  if (saved && state.response.incidents.some(item => item.id === saved.result_ref)) chat.incidentId = saved.result_ref;
}

// The server's pending list is authoritative: it drops confirmed and superseded cards.
export function syncCards(chat, pending) {
  chat.cards = (pending || []).filter(card => card.status === "pending");
}

export async function chatTurn(chat, message, artifacts, locale, requestId, consent) {
  if (!chat.id) {
    const conversation = await request("/api/chat/conversations","POST",{locale,...(chat.focus ? {focus:chat.focus} : {})});
    if (!isCurrent(chat)) return;
    if (!/^chat-[0-9a-f]{32}$/.test(conversation.conversation_id || "")) throw new Error("The service did not return a conversation.");
    chat.id = conversation.conversation_id;
    chat.expires = conversation.expires_at;
  }
  return request(`/api/chat/conversations/${chat.id}/turns`,"POST",{
    request_id:requestId, message, locale, consent:consent === true, ...(artifacts.length ? {artifacts} : {})
  });
}

export async function confirmCard(chat, card, id, edits) {
  return mutation(`/api/chat/conversations/${chat.id}/cards/${encodeURIComponent(card.card_id)}/confirm`,
    "POST",{request_id:id,...(edits ? {edits} : {})},"");
}

export function artifactFrom(kind, fields) {
  const read = name => (fields[name] || "").trim();
  if (kind === "invoice") {
    const side = prefix => Object.fromEntries(["supplier","reference","amount","bank"].map(key => [key,read(`${prefix}_${key}`)]));
    return {kind,previous:side("previous"),incoming:side("incoming"),reference_confirmed:fields.reference_confirmed === true};
  }
  if (kind === "message") return {kind,sender:read("sender"),identity:"",subject:read("subject"),body:read("body"),
    ...(read("trusted_domain") ? {trusted_domain:read("trusted_domain")} : {})};
  if (kind === "url") return {kind,url:read("url"),...(read("trusted_domain") ? {trusted_domain:read("trusted_domain")} : {})};
  return null;
}

export async function saveReview(artifact, id) {
  const {kind, ...input} = artifact;
  const inputs = kind === "message" ? {sender:input.sender,identity:"",subject:input.subject,
    message:input.body,trusted_domain:input.trusted_domain || "",reference:""} :
    kind === "url" ? {url:input.url,trusted_domain:input.trusted_domain || ""} : input;
  const result = await mutation("/api/verify/investigations","POST",{request_id:id,kind,asset_ids:[],inputs},"");
  const review = result.response.investigations.find(item => item.id === `verify-${id}`);
  if (!review) throw new Error("The service did not return the saved review.");
  return review;
}

export async function saveIncident(chat, id) {
  const review = state.response.investigations.find(item => item.id === chat.reviewId);
  const url = review ? `/api/verify/investigations/${review.id}/escalate` : "/api/recover/incidents";
  const payload = {request_id:id,category:"guided",description:"Business reported exposure in the conversation.",
    exposures:chat.exposures,symptoms:chat.symptom ? [chat.symptom] : [],resources:[],asset_ids:[],finding_ids:[]};
  if (review) payload.confirmed_exposure = true;
  const result = await mutation(url,"POST",payload,"");
  const incident = result.response.incidents.find(item => review ? item.investigation_id === review.id : item.id === `incident-${id}`);
  if (!incident) throw new Error("The service did not return the saved incident.");
  return incident;
}
