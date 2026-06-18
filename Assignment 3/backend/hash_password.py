"""Utility: generate bcrypt hashes for seed data.
Run:  python hash_password.py password123
"""
import sys, bcrypt
pwd = (sys.argv[1] if len(sys.argv) > 1 else "password123").encode()
print(bcrypt.hashpw(pwd, bcrypt.gensalt()).decode())
