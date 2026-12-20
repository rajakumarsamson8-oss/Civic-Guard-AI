from app import create_app
app = create_app()
from database import db
from models import User

email = input("Enter your registered email: ").strip().lower()

with app.app_context():
    user = User.query.filter_by(email=email).first()

    if user is None:
        print("Account not found. Check the email.")
    else:
        user.role = "admin"
        db.session.commit()
        print("Success! Your account is now an ADMIN.")
        print("Email:", user.email)
        print("Role:", user.role)