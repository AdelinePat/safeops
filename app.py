from dotenv import load_dotenv
load_dotenv()

from config import vuln_app
import os

# start the app on port 5000 with uvicorn (Connexion 3 is an ASGI app, there is no Werkzeug debugger)
if __name__ == '__main__':
    host = os.getenv('SERVER_IP', '127.0.0.1')
    vuln_app.run(host=host, port=5000)
