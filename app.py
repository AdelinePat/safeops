from dotenv import load_dotenv
load_dotenv()

from config import vuln_app, db
from models.user_model import User
import os

# create missing tables (never drops data) and the accounts defined in the environment
with vuln_app.app.app_context():
    db.create_all()
    User.init_db_users()

# start the app on port 5000 with uvicorn (Connexion 3 is an ASGI app, there is no Werkzeug debugger)
if __name__ == '__main__':
    host = os.getenv('SERVER_IP', '127.0.0.1')
    # server_header=False: do not announce the server software in the "Server" header (#35)
    vuln_app.run(host=host, port=5000, server_header=False)
