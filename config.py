import os
import re
import json
import logging
from http import HTTPStatus
import connexion
from flask_sqlalchemy import SQLAlchemy
from starlette.exceptions import HTTPException as StarletteHTTPException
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

logger = logging.getLogger(__name__)


def error_response(status, message, headers=None):
    # every error of the API has the same shape: {"status": "fail", "message": ...}
    body = json.dumps({"status": "fail", "message": message})
    return ConnexionResponse(status_code=status, body=body, content_type="application/json", headers=headers)


def custom_problem_handler(request, error):
    message = getattr(error, "detail", None) or "An error occurred"
    if error.status == 400 and "is a required property" not in message:
        # Connexion's validation messages quote the submitted value (passwords included): never echo it back
        field = re.search(r" - '([^']+)'$", message)
        if field:
            message = f"Invalid value for '{field.group(1)}'"
        elif "Failed validating" in message:
            # URL parameter: Connexion's message holds the value and the whole schema, but not the parameter name
            message = "Invalid URL parameter."
        else:
            message = "Invalid request body."
    return error_response(error.status, message)


def http_error_handler(request, error):
    # unknown route (404), wrong method (405), abort() in a view: Starlette errors, not ProblemException
    return error_response(error.status_code, HTTPStatus(error.status_code).phrase, error.headers)


def internal_error_handler(request, error):
    # unexpected bug: full traceback in the logs, nothing internal in the response
    logger.error("Unhandled error on %s %s", request.method, request.url.path, exc_info=error)
    return error_response(500, "Internal server error.")


vuln_app.add_error_handler(ProblemException, custom_problem_handler)
vuln_app.add_error_handler(StarletteHTTPException, http_error_handler)
vuln_app.add_error_handler(Exception, internal_error_handler)

# Swagger UI (/ui/) and the raw spec (/openapi.json) only in development
vuln_app.add_api('openapi3.yml', swagger_ui_options=SwaggerUIOptions(swagger_ui=IS_DEVELOPMENT, serve_spec=IS_DEVELOPMENT))