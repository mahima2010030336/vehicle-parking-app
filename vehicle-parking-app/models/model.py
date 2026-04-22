from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash

db = SQLAlchemy()

#Users data model for managing user accounts
class Users(db.Model):
    __tablename__ = 'users'
    users_id = db.Column(db.Integer, primary_key=True)
    users_name = db.Column(db.String(100), unique=True, nullable=False)
    password = db.Column(db.String(255), nullable=False)
    full_name = db.Column(db.String(100), nullable=False)
    user_address = db.Column(db.String(100), nullable=False)
    pin_code = db.Column(db.String(100), nullable=False)

    users_bookings = db.relationship('Booking', back_populates='booking_user', cascade='all, delete-orphan')

# Parking data model for managing parking lots
class Parking(db.Model):
    __tablename__ = 'parking'
    parking_id = db.Column(db.Integer, primary_key=True)
    location_name = db.Column(db.String(100), unique=True, nullable=False)
    parking_address = db.Column(db.String(100), nullable=False)
    pin_code = db.Column(db.String(100), nullable=False)
    parking_price = db.Column(db.String(100), nullable=False)
    number_of_spots = db.Column(db.Integer, nullable=False)

    parking_spots = db.relationship('ParkingSpot', back_populates='parkingspot_parking', cascade='all, delete-orphan')

# ParkingSpot data model for managing individual parking spots
class ParkingSpot(db.Model):
    __tablename__ = 'ParkingSpot'
    parkingspot_id = db.Column(db.Integer, primary_key=True)
    parking_id = db.Column(db.Integer, db.ForeignKey('parking.parking_id'), nullable=False)
    parkingspot_spot_number = db.Column(db.Integer, nullable=False)
    parkingspot_status = db.Column(db.String(100), nullable=False, default='A')

    parkingspot_parking = db.relationship('Parking', back_populates='parking_spots')
    parkingspot_bookings = db.relationship('Booking', back_populates='booking_spot', cascade='all, delete-orphan')


# Booking data model for managing parking bookings
class Booking(db.Model):
    __tablename__ = 'booking'
    booking_id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.users_id'), nullable=False)
    spot_id = db.Column(db.Integer, db.ForeignKey('ParkingSpot.parkingspot_id'), nullable=False)
    start_time = db.Column(db.DateTime, nullable=False)
    end_time = db.Column(db.DateTime, nullable=False)
    status = db.Column(db.String(100), nullable=False, default='O')
    vehicle_number = db.Column(db.String(100), nullable=False)
    parking_cost = db.Column(db.Float, nullable=False)

    booking_user = db.relationship('Users', back_populates='users_bookings')
    booking_spot = db.relationship('ParkingSpot', back_populates='parkingspot_bookings')

# Function to create an admin user
def init_admin():
    admin = Users.query.filter_by(users_name='admin').first()
    if not admin:
        admin = Users(
            users_name='admin',
            password=generate_password_hash('app123', method='pbkdf2:sha256'),
            full_name='Admin',
            user_address='admin123',
            pin_code='123456'
        )
        db.session.add(admin)
        db.session.commit()
