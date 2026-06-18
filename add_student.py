"""
Standalone script to register a new person via webcam.
Usage: python add_student.py
"""
import db
from attendance_core import AttendanceSystem

db.init_db()

roll_no = input("Enter Roll No : ").strip()
user_id = input("Enter User ID : ").strip()
name    = input("Enter Full Name: ").strip()

print(f"\nRegistering '{name}'... please look at the camera.")
sys = AttendanceSystem()
ok = sys.register(roll_no=roll_no, user_id=user_id, name=name, samples=5)

if ok:
    print(f"✓ '{name}' registered successfully.")
else:
    print("✗ Failed to capture face. Check your webcam.")
