import subprocess
import sys

# Use gh CLI to push (handles auth internally)
print("Configuring gh CLI...")

# First, set the token
result = subprocess.run(
    ['gh', 'auth', 'set-git-protocol', 'https'],
    capture_output=True,
    text=True
)
print(f"set-git-protocol: {result.stdout}")

# Now try to push using gh
print("\nPushing with gh CLI...")
result = subprocess.run(
    ['gh', 'repo', 'set-default', 'teodorbrejan/documentador-kag-v2'],
    cwd=r'D:\documentador-main',
    capture_output=True,
    text=True
)
print(f"set-default: {result.stdout} {result.stderr}")

# Try push
result = subprocess.run(
    ['gh', 'repo', 'sync', '--source', 'teodorbrejan/documentador-kag-v2'],
    cwd=r'D:\documentador-main',
    capture_output=True,
    text=True,
    timeout=60
)
print(f"sync: {result.stdout} {result.stderr}")

# Alternative: use git push with gh auth
print("\nTrying git push with gh credential helper...")
result = subprocess.run(
    ['git', 'config', '--local', 'credential.helper', 'gh'],
    cwd=r'D:\documentador-main',
    check=True
)

result = subprocess.run(
    ['git', 'push', '-u', 'origin', 'main'],
    cwd=r'D:\documentador-main',
    capture_output=True,
    text=True,
    timeout=60
)

if result.returncode == 0:
    print("SUCCESS: Push completado con gh!")
    print(result.stdout)
    sys.exit(0)
else:
    print(f"ERROR: {result.returncode}")
    print(result.stderr)
    sys.exit(1)
