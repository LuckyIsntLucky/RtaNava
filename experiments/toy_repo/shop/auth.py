USERS = {"bob": "secret", "alice": "hunter2"}
ADMINS = {"alice"}


def login(user, password):
    return USERS.get(user) == password


def is_admin(user):
    return user in ADMINS
