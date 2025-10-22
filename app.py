from flask import Flask
from routes.nse_routes import nse_bp

def create_app():
    app = Flask(__name__)
    app.register_blueprint(nse_bp, url_prefix="/api/nse")
    return app

if __name__ == "__main__":
    app = create_app()
    app.run(debug=True, port=5000)
