"""Create 12 users, 3 groups and chat history only in a new state file."""

from .engines import selected_mode
from .repository import Repository, default_path

TEAMS = (
    (
        "RVCE after class",
        ("sai", "diya", "aditya", "sana"),
        ("Meet after lab on Saturday?", "Cafe and a walk?", "I'll start a poll."),
    ),
    (
        "Koramangala coffee",
        ("ishan", "nisha", "ria", "arjun"),
        ("Filter coffee this week?", "Count me in!"),
    ),
    (
        "Namma Metro crew",
        ("anjali", "dhruv", "neha", "rahul"),
        ("Who is free after lunch?", "A movie sounds good."),
    ),
)


def populate(db):
    homes = sorted(db.engine.homes)
    # Select central homes in each graph, so short trips leave time for multiple stops.
    homes.sort(key=lambda h: abs(h // 15 - 5) + abs(h % 15 - 7))
    people = []
    with db.transaction():
        for title, names, lines in TEAMS:
            group_users = []
            for name in names:
                user, key = db.signup(name, homes[len(people)])
                people.append((user, key))
                group_users.append(user)
            group = db.create_group(group_users[0].id, title)
            for u in group_users[1:]:
                db.add_member(group, u.username)
            for user, line in zip(group_users, lines):
                db.send(group, user.id, line)
    return people


def main():
    mode = selected_mode()
    path = default_path(mode)
    if path.exists():
        raise SystemExit(
            "Existing state left untouched. Choose a new W2_STATE to seed another demo."
        )
    users = populate(Repository(path, mode))
    print("Private demo tokens. Save these now. Do not commit or share them.")
    for user, token in users:
        print(user.username, user.id, user.homeNodeId, token)


if __name__ == "__main__":
    main()
