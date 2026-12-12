from flask import Response, abort
from config import IS_DEVELOPMENT

from models.user_model import *

def populate_db():
    # destructive reset with demo accounts: development only,
    # elsewhere it answers exactly like an unknown route
    if not IS_DEVELOPMENT:
        abort(404)
    db.drop_all()
    db.create_all()
    User.init_db_users()
    response_text = '{ "message": "Database populated." }'
    response = Response(response_text, 200, mimetype='application/json')
    return response

def basic():
    response_text = '{ "message": "VAmPI the Vulnerable API", "help": "VAmPI is a vulnerable on purpose API. It was ' \
                    'created in order to evaluate the efficiency of third party tools in identifying vulnerabilities ' \
                    'in APIs but it can also be used in learning/teaching purposes. }'
    response = Response(response_text, 200, mimetype='application/json')
    return response
