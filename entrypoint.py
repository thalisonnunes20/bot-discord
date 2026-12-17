import os
import sys


def _drop_privileges() -> None:
    if not hasattr(os, 'geteuid') or os.geteuid() != 0:
        return

    try:
        import pwd

        pw = pwd.getpwnam('appuser')
        data_dir = '/app/data'
        if os.path.isdir(data_dir):
            os.chown(data_dir, pw.pw_uid, pw.pw_gid)
            for root, dirs, files in os.walk(data_dir, followlinks=False):
                for name in dirs + files:
                    target = os.path.join(root, name)
                    if not os.path.islink(target):
                        os.chown(target, pw.pw_uid, pw.pw_gid)

        os.initgroups(pw.pw_name, pw.pw_gid)
        os.setgid(pw.pw_gid)
        os.setuid(pw.pw_uid)
        os.environ['HOME'] = pw.pw_dir
    except Exception as exc:
        print(f'Warning: could not drop root privileges: {exc}', file=sys.stderr)


if __name__ == '__main__':
    _drop_privileges()
    os.execvp(sys.executable, [sys.executable, 'bot.py'])
