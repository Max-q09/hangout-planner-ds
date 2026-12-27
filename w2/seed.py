"""Create 12 users, 3 groups and chat history only in a new state file."""

import secrets

from .engines import selected_mode
from .passwords import hash_password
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


def populate(db, password=None):
    """One password for everybody. Without it, the sample users only have their tokens."""
    hashed = hash_password(password) if password else ""
    homes = sorted(db.engine.homes)
    # Select central homes in each graph, so short trips leave time for multiple stops.
    homes.sort(key=lambda h: abs(h // 15 - 5) + abs(h % 15 - 7))
    people = []
    with db.transaction():
        for title, names, lines in TEAMS:
            group_users = []
            for name in names:
                user, key = db.signup(name, homes[len(people)], hashed)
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
    password = secrets.token_urlsafe(9)
    users = populate(Repository(path, mode), password)
    print("Password for every sample user:", password)
    print("Save it now. It is not shown again. The last column is a token for the API docs.")
    for user, token in users:
        print(user.username, user.id, user.homeNodeId, token)


if __name__ == "__main__":
    main()
