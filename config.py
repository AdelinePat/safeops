import os
import connexion
from flask import jsonify
from flask_sqlalchemy import SQLAlchemy
from connexion.exceptions import ProblemException, OAuthProblem
from dotenv import load_dotenv
load_dotenv()

# single source of truth for the environment: anything other than 'development' is treated as production
IS_DEVELOPMENT = os.getenv('ENVIRONMENT', 'production') == 'development'

vuln_app = connexion.App(__name__, specification_dir='./openapi_specs')

SQLALCHEMY_DATABASE_URI = 'sqlite:///' + os.path.join(vuln_app.app.root_path, 'database/database.db')
vuln_app.app.config['SQLALCHEMY_DATABASE_URI'] = SQLALCHEMY_DATABASE_URI
vuln_app.app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

secret_key = os.getenv('SECRET_KEY', '')
if len(secret_key) < 32:
    raise RuntimeError('SECRET_KEY is missing or too short, see .env.example')
vuln_app.app.config['SECRET_KEY'] = secret_key
# start the db
db = SQLAlchemy(vuln_app.app)

def custom_problem_handler(error):
    # Custom error handler for clarity in structure
    response = jsonify({
        "status": "fail",
        "message": getattr(error, "detail", "An error occurred"),
    })
    response.status_code = error.status
    return response
vuln_app.add_error_handler(ProblemException, custom_problem_handler)

def custom_auth_handler(error):
    # Connexion's OAuthProblem is a werkzeug Unauthorized, not a ProblemException
    response = jsonify({"status": "fail", "message": error.description})
    response.status_code = 401
    return response
vuln_app.add_error_handler(OAuthProblem, custom_auth_handler)

vuln_app.add_api('openapi3.yml')
