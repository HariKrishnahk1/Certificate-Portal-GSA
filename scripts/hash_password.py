"""Generate a bcrypt password hash for ADMIN_1_PASSWORD_HASH or ADMIN_2_PASSWORD_HASH."""

import getpass
import sys

import bcrypt


def main() -> None:
    if len(sys.argv) > 1:
        password = sys.argv[1]
    else:
        password = getpass.getpass("Enter admin password to hash: ")
    if not password:
        print("Password cannot be empty.", file=sys.stderr)
        sys.exit(1)
    hashed = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")
    print(hashed)


if __name__ == "__main__":
    main()
