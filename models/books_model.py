from config import db
from sqlalchemy.orm import relationship
from sqlalchemy import ForeignKey


class Book(db.Model):
    __tablename__ = 'books'
    # a title is unique per user, not across users: another user's titles must not collide (#38)
    __table_args__ = (db.UniqueConstraint('user_id', 'book_title', name='uq_books_user_title'),)
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    book_title = db.Column(db.String(128), nullable=False)
    secret_content = db.Column(db.String(128), nullable=False)

    user_id = db.Column(db.Integer, ForeignKey('users.id'))
    user = relationship("User", back_populates="books")

    def __init__(self, book_title, secret_content, user_id=user_id):
        self.book_title = book_title
        self.secret_content = secret_content
        self.user_id = user_id

    def __repr__(self):
        # for logs and debugging only; never includes the secret
        return f"<Book id={self.id} title={self.book_title!r} user_id={self.user_id}>"

    def json(self):
        return {'book_title': self.book_title, 'user': self.user.username}
