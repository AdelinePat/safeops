import datetime
import jwt
from sqlalchemy.orm import relationship
from config import db, vuln_app, IS_DEVELOPMENT
# from app import alive
from models.books_model import Book
from random import randrange
from werkzeug.security import generate_password_hash, check_password_hash
import os

# token alive for how many seconds?
alive = int(os.getenv('tokentimetolive', 60))

class User(db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True, unique=True, autoincrement=True)
    username = db.Column(db.String(128), unique=True, nullable=False)
    password = db.Column(db.String(256), nullable=False)
    email = db.Column(db.String(128), nullable=False)
    admin = db.Column(db.Boolean, nullable=False, default=False)

    # deleting a user also deletes their books (no orphan book left behind)
    books = relationship("Book", order_by=Book.id, back_populates="user", cascade="all, delete-orphan")

    def __init__(self, username, password, email, admin=False):
        self.username = username
        self.email = email
        self.set_password(password)
        self.admin = admin

    def __repr__(self):
        # for logs and debugging only, never used as a response; no email (personal data)
        return f"<User id={self.id} username={self.username!r}>"

    def set_password(self, password):
        self.password = generate_password_hash(password)
    
    def check_password(self, password):
        return check_password_hash(self.password, password)

    def encode_auth_token(self, user_id):
        payload = {
            'exp': datetime.datetime.utcnow() + datetime.timedelta(days=0, seconds=alive),
            'iat': datetime.datetime.utcnow(),
            'sub': user_id
        }
        return jwt.encode(
            payload,
            vuln_app.app.config.get('SECRET_KEY'),
            algorithm='HS256'
        )

    @staticmethod
    def decode_auth_token(auth_token):
        try:
            payload = jwt.decode(auth_token, vuln_app.app.config.get('SECRET_KEY'), algorithms=["HS256"])
            return payload
        except jwt.ExpiredSignatureError:
            return {'error': 'Signature expired. Please log in again.'}
        except jwt.InvalidTokenError:
            return {'error': 'Invalid token. Please log in again.'}

    @staticmethod
    def bearer_info(token):
        # used by Connexion (x-bearerInfoFunc): returning None rejects the request with 401
        payload = User.decode_auth_token(token)
        if 'error' in payload:
            return None
        return payload

    def json(self):
        return {'username': self.username, 'email': self.email}

    def json_debug(self):
        return {'username': self.username, 'email': self.email, 'admin': self.admin}

    @staticmethod
    def get_all_users():
        return [User.json(user) for user in User.query.all()]

    @staticmethod
    def get_all_users_debug():
        return [User.json_debug(user) for user in User.query.all()]

    @staticmethod
    def get_user(username):
        return User.query.filter_by(username=username).first()

    @staticmethod
    def register_user(username, password, email, admin=False):
        new_user = User(username=username, password=password, email=email, admin=admin)
        randomint = str(randrange(100))
        new_user.books = [Book(book_title="bookTitle" + randomint, secret_content="secret for bookTitle" + randomint)]
        db.session.add(new_user)
        db.session.commit()

    @staticmethod
    def delete_user(username):
        user = User.query.filter_by(username=username).first()
        if not user:
            return False
        # ORM delete (not a bulk query delete) so the cascade also removes the user's books
        db.session.delete(user)
        db.session.commit()
        return True

    @staticmethod
    def init_db_users():
        # accounts come from the environment, never hardcoded; existing accounts are left untouched
        admin_username = os.getenv('ADMIN_USERNAME', 'admin')
        admin_password = os.getenv('ADMIN_PASSWORD', '')
        if len(admin_password) < 12:
            raise RuntimeError('ADMIN_PASSWORD is missing or too short, see .env.example')
        User.create_if_missing(admin_username, admin_password, "admin@mail.com", True)

        # demo accounts only in development, and only when DEMO_PASSWORD is set
        demo_password = os.getenv('DEMO_PASSWORD', '')
        if IS_DEVELOPMENT and demo_password:
            if len(demo_password) < 12:
                raise RuntimeError('DEMO_PASSWORD is too short (at least 12 characters), see .env.example')
            User.create_if_missing("name1", demo_password, "mail1@mail.com")
            User.create_if_missing("name2", demo_password, "mail2@mail.com")

    @staticmethod
    def create_if_missing(username, password, email, admin=False):
        if not User.query.filter_by(username=username).first():
            User.register_user(username, password, email, admin)
