import os
import json
import connexion
from flask_sqlalchemy import SQLAlchemy
from connexion.exceptions import ProblemException
from connexion.lifecycle import ConnexionResponse
from connexion.options import SwaggerUIOptions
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

def custom_problem_handler(request, error):
    # Custom error handler for clarity in structure
    body = {
        "status": "fail",
        "message": getattr(error, "detail", "An error occurred"),
    }
    return ConnexionResponse(status_code=error.status, body=json.dumps(body), content_type="application/json")
vuln_app.add_error_handler(ProblemException, custom_problem_handler)

# Swagger UI (/ui/) and the raw spec (/openapi.json) only in development
vuln_app.add_api('openapi3.yml', swagger_ui_options=SwaggerUIOptions(swagger_ui=IS_DEVELOPMENT, serve_spec=IS_DEVELOPMENT))