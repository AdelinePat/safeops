import jsonschema
from sqlalchemy.exc import IntegrityError

from api_views.users import token_validator, error_message_helper, get_current_user
from config import db
from api_views.json_schemas import *
from flask import jsonify, Response, request, json
from models.user_model import User
from models.books_model import Book


def get_all_books():
    user, error = get_current_user()
    if error:
        return error
    books = Book.query.all() if user.admin else Book.query.filter_by(user_id=user.id).all()
    return jsonify({'Books': [book.json() for book in books]})


def add_new_book():
    request_data = request.get_json()
    try:
        jsonschema.validate(request_data, add_book_schema)
    except jsonschema.exceptions.ValidationError:
        return Response(error_message_helper("Please provide a proper JSON body."), 400, mimetype="application/json")
    user, error = get_current_user()
    if error:
        return error
    # check if the caller already has this book title (titles are unique per user)
    if Book.query.filter_by(user=user, book_title=request_data.get('book_title')).first():
        return Response(error_message_helper("Book Already exists!"), 400, mimetype="application/json")
    db.session.add(Book(book_title=request_data.get('book_title'), secret_content=request_data.get('secret'),
                        user_id=user.id))
    try:
        db.session.commit()
    except IntegrityError:  # same title added twice at the same time by the same user
        db.session.rollback()
        return Response(error_message_helper("Book Already exists!"), 400, mimetype="application/json")
    return Response(json.dumps({'status': 'success', 'message': 'Book has been added.'}), 200,
                    mimetype="application/json")


def get_by_title(book_title):
    resp = token_validator(request.headers.get('Authorization'))
    if "error" in resp:
        return Response(error_message_helper(resp), 401, mimetype="application/json")
    else:
        user = User.query.filter_by(username=resp['sub']).first()
        book = Book.query.filter_by(user=user, book_title=str(book_title)).first()
        if book:
            responseObject = {
                'book_title': book.book_title,
                'secret': book.secret_content,
                'owner': book.user.username
            }
            return Response(json.dumps(responseObject), 200, mimetype="application/json")
        else:
            return Response(error_message_helper("Book not found!"), 404, mimetype="application/json")