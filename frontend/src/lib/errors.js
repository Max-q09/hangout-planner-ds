const COPY = {
  duplicate_username: "That username is taken. Try another.",
  unknown_username: "No one has signed up with that username yet.",
  duplicate_member: "They're already in this group.",
  open_poll_exists: "This group already has an open poll.",
  missing_responses: "Everyone has to answer before the poll can close.",
  poll_closed: "This poll has already closed.",
  poll_not_closed: "This poll is still open.",
  unauthorized: "This phone's sign-in isn't recognised by the planner any more. Sign in again.",
  storage_unavailable: "The planner couldn't save that. Try again.",
  no_recommendation: "No spot fits everyone's answers, so there's no itinerary.",
  w3_required: "The planner is running without routing, so this part isn't available.",
  group_not_found: "This group doesn't exist any more.",
  poll_not_found: "This poll doesn't exist.",
};

export function explain(error) {
  if (!error) return "";
  if (error.code && COPY[error.code]) return COPY[error.code];
  if (error.status === undefined)
    return "Can't reach the planner. Check that the laptop is running it and this phone is on the same Wi-Fi.";
  if (error.status === 403) return error.message || "You don't have access to this.";
  return error.message || "Something went wrong. Try again.";
}
