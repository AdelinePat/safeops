from dotenv import load_dotenv
load_dotenv()

from config import vuln_app, db, IS_DEVELOPMENT
from models.user_model import User
import os

# Expose the underlying Flask application for Flask CLI
app = vuln_app.app

# create missing tables (never drops data) and the accounts defined in the environment
with app.app_context():
    db.create_all()
    User.init_db_users()

# start the app with port 5000 and debug on!
if __name__ == '__main__':
    debug = IS_DEVELOPMENT
    host = os.getenv('SERVER_IP', '127.0.0.1')
    if debug and host != '127.0.0.1':
        raise SystemExit('Debug mode is only allowed on 127.0.0.1')
    vuln_app.run(host=host, port=5000, debug=debug)