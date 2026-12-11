from dotenv import load_dotenv
load_dotenv()

from config import vuln_app
import os

# Expose the underlying Flask application for Flask CLI
app = vuln_app.app

'''
 Decide if you want to server a vulnerable version or not!
 DO NOTE: some functionalities will still be vulnerable even if the value is set to 0
          as it is a matter of bad practice. Such an example is the debug endpoint.
'''

# start the app with port 5000 and debug on!
if __name__ == '__main__':
    debug = os.getenv('ENVIRONMENT', 'production') == 'development'
    host = os.getenv('SERVER_IP', '127.0.0.1')
    if debug and host != '127.0.0.1':
        raise SystemExit('Debug mode is only allowed on 127.0.0.1')
    vuln_app.run(host=host, port=5000, debug=debug)