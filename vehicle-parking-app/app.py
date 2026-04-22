from flask import Flask
from models.model import db, init_admin
from controllers.controller import register_routes

def start_app():
    app = Flask(__name__)
    app.config['SECRET_KEY'] = 'app123'
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///parkingdata.db'
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

    db.init_app(app)

    with app.app_context():
        db.create_all()
        init_admin()

    register_routes(app)
    return app


if __name__ == '__main__':
    app = start_app()
    app.run(debug=True)
