const COPY = {
  duplicate_username: "That username is taken. Try another.",
  wrong_login: "That username and password don't match.",
  too_many_tries: "Too many wrong passwords. Wait a minute, then try again.",
  unknown_username: "No one has signed up with that username yet.",
  duplicate_member: "They're already in this group.",
  open_poll_exists: "This group already has an open poll.",
  missing_responses: "Everyone has to answer before the poll can close.",
  poll_closed: "This poll has already closed.",
  poll_not_closed: "This poll is open, so answers can still change.",
  unauthorized: "This phone's sign-in isn't recognised by the planner any more. Sign in again.",
  storage_unavailable: "The planner couldn't save that. Try again.",
  no_recommendation: "No spot fits everyone's answers, so there's no itinerary.",
  w3_required: "The planner is running without routing, so this part isn't available.",
  group_not_found: "This group doesn't exist any more.",
  message_not_found: "That message isn't here any more.",
  media_not_found: "That file isn't available any more.",
  file_too_large: "Files can be up to 10 MB.",
  invite_not_found: "This invite link no longer works. Ask for a new one.",
  last_admin: "Make someone else an admin first.",
  already_invited: "They already have an invite. They just haven't answered it yet.",
  ask_not_found: "That invite is no longer open.",
  still_voting: "The group is still voting on the plan.",
  vote_over: "This vote has finished.",
  no_votes: "Nobody has voted yet.",
  tied_vote: "Some plans are tied. Choose one of them.",
  not_leading: "Another plan has more votes now.",
  no_plan: "There's no plan to reply to yet.",
  poll_not_found: "This poll doesn't exist.",
};

export function explain(error) {
  if (!error) return "";
  if (error.code && COPY[error.code]) return COPY[error.code];
  if (error.status === undefined)
    return location.protocol === "https:"
      ? "Can't reach the planner. Check your internet connection. If nobody has used the app for a while, it can take a minute to wake up."
      : "Can't reach the planner. Check that the laptop is running it and this phone is on the same Wi-Fi.";
  if (error.status === 403) return error.message || "You don't have access to this.";
  return error.message || "Something went wrong. Try again.";
}
