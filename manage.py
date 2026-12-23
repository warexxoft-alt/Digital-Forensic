"""Command line administration (run on the server, by administrators only).

  python manage.py create-admin
  python manage.py protect               encrypt course content and data; restrict file permissions
  python manage.py recovery-key          print the master key: store it offline
  python manage.py bind-machine          make the key file unusable on any other computer
  python manage.py restore-key           enter a recovery key
  python manage.py backup FILE           encrypted database backup
  python manage.py restore FILE          restore an encrypted backup (stop the app first)
"""
import getpass
import sys
from pathlib import Path

from dfir import crypto, db, package, security


def create_admin():
    db.init()
    username = input("Username: ")
    name = input("Full name: ")
    email = input("E-mail: ")
    pw = getpass.getpass("Password: ")
    if pw != getpass.getpass("Repeat: "):
        raise SystemExit("Passwords do not match.")
    try:
        security.register(username, name, email, pw, role="admin", status="active")
    except security.AuthError as e:
        raise SystemExit(str(e))
    print("Administrator created.")


def backup(dest):
    db.init()
    Path(dest).parent.mkdir(parents=True, exist_ok=True)
    Path(dest).write_bytes(package.database_backup())
    print("Encrypted backup written to", dest)


def restore(src):
    data = crypto.open_bytes(Path(src).read_bytes())
    if not data.startswith(b"SQLite format 3"):
        raise SystemExit("Not a database backup.")
    if input(f"Replace {db.path()}? Type YES: ") != "YES":
        raise SystemExit("Cancelled.")
    for suffix in ("-wal", "-shm"):
        Path(str(db.path()) + suffix).unlink(missing_ok=True)
    db.path().write_bytes(data)
    print("Restored.")


def main(args):
    match args:
        case ["create-admin"]:
            create_admin()
        case ["protect"]:
            package.seal()
            print("Content and data encrypted. Key:", "DFIR_MASTER_KEY" if "DFIR_MASTER_KEY" in __import__("os").environ
                  else crypto.key_file(), "\nNow run: python manage.py recovery-key, and store the result offline.")
        case ["recovery-key"]:
            print(crypto.master_key_text())
        case ["bind-machine"]:
            crypto.bind_to_machine()
            print("Key bound to this computer. Keep the recovery key offline.")
        case ["restore-key"]:
            crypto.restore_key(getpass.getpass("Recovery key: ").strip())
            print("Key restored.")
        case ["backup", dest]:
            backup(dest)
        case ["restore", src]:
            restore(src)
        case _:
            raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
