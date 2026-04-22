from sqlalchemy.exc import IntegrityError
from flask import render_template, request, redirect, url_for, session, flash
from models.model import db, Users, Parking, Booking, ParkingSpot
from sqlalchemy import desc
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash
import re
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import io
import base64
from collections import defaultdict

#Regex for verifying patterns
ALPHA_REGEX = r'^[A-Za-z\s]+$'
ADDRESS_REGEX = r'^[A-Za-z0-9\s,./-]+$'

#Routing starts here
def register_routes(app):
    #Home page routing
    @app.route('/')
    def home_page():
        user_info = None
        if 'user_id' in session:
            user_info = Users.query.get(session['user_id'])
        return render_template('index.html', user=user_info)
    
    #Login page routing
    @app.route('/login', methods=['GET', 'POST'])
    def login_page():
        if request.method == 'POST':
            eu_username = request.form['username']
            eu_password = request.form['password']

            user_info = Users.query.filter_by(users_name=eu_username).first()

            if user_info and check_password_hash(user_info.password, eu_password):
                session['username'] = user_info.users_name
                session['user_id'] = user_info.users_id

                if user_info.users_name == 'admin':
                    return redirect(url_for('admin_dashboard'))
                else:
                    return redirect(url_for('user_dashboard'))
            else:
                return render_template('login.html', error='Invalid username or password')

        return render_template('login.html')

    #Routing for logout
    @app.route('/logout')
    def logout():
        session.clear()
        return redirect(url_for('login_page'))
    
    #Routing for admin dashboard page
    @app.route('/admin_dashboard', methods=['GET', 'POST'])
    def admin_dashboard():
        if session.get('username') != 'admin':
            return redirect(url_for('login'))

        total_uc = Users.query.filter(Users.users_name != 'admin').count()
        active_uc = db.session.query(Users.users_id).join(Booking).filter(Booking.status == 'O').distinct().count()

        parking_info = Parking.query.all()

        # Syncing status of each parking spot
        total_sc = 0
        active_sc = 0
        for pl in parking_info:
            for ps in pl.parking_spots:
                active_b = False
                for pb in ps.parkingspot_bookings:
                    if pb.status == 'O':
                        active_b = True
                        break 
                if active_b:
                    ps.parkingspot_status = 'O'
                else:
                    ps.parkingspot_status = 'A'

            total_sc += len(pl.parking_spots)
            active_sc += sum(1 for s in pl.parking_spots if s.parkingspot_status == 'O')

        booking_info = Booking.query.order_by(desc(Booking.start_time)).all()

        recent_activity = []
        for p_booking in booking_info:
            user = p_booking.booking_user.full_name
            pl_spot_id = p_booking.spot_id
            recent_activity.append((p_booking.start_time, f"{user} booked spot #{pl_spot_id} at {p_booking.start_time:%Y-%m-%d %H:%M}"))

            if p_booking.status != 'O' and p_booking.end_time > p_booking.start_time:
                recent_activity.append((p_booking.end_time, f"{user} released spot #{pl_spot_id} at {p_booking.end_time:%Y-%m-%d %H:%M}"))

        sorted_ra = sorted(recent_activity, key=lambda x: x[0], reverse=True)
        five_ra = sorted_ra[:5]
        ra = []
        for r in five_ra:
            if r[1] not in ra:
                ra.append(r[1])
        recent_activity = ra

        return render_template('admin_dashboard.html', total_uc=total_uc, active_uc=active_uc, total_sc=total_sc, active_sc=active_sc, recent_activity=recent_activity)


    #Routing for new user page
    @app.route('/signup', methods=['GET', 'POST'])
    def signup():
        if request.method == 'POST':
            nu_username = request.form['username'].strip()
            nu_password = request.form['password'].strip()
            nu_fullname = request.form['fullname'].strip()
            nu_address = request.form['address'].strip()
            nu_pincode = request.form['pincode'].strip()

            if not all([nu_username, nu_password, nu_fullname, nu_address, nu_pincode]):
                flash("All fields need to be filled.", "warning")
                return render_template('signup.html')

            if len(nu_password) < 6:
                flash("Password must be minimum of 6 characters.", "warning")
                return render_template('signup.html')

            if not nu_pincode.isdigit() or len(nu_pincode) != 6:
                flash("Pincode must be a 6-digit number.", "warning")
                return render_template('signup.html')

            if Users.query.filter_by(users_name=nu_username).first():
                flash("Username is already registered. Choose different one.", "warning")
                return render_template('signup.html')

            user = Users(users_name=nu_username, password=generate_password_hash(nu_password, method='pbkdf2:sha256'), full_name=nu_fullname, user_address=nu_address, pin_code=nu_pincode)
            db.session.add(user)
            db.session.commit()

            flash("Successfully registered. Please log in.", "info")
            return redirect(url_for('login_page'))

        return render_template('signup.html')
    
    #Routing for user dashboard page
    @app.route('/user_dashboard', methods=['GET', 'POST'])
    def user_dashboard():
        if session.get('username') is None:
            return redirect(url_for('login_page'))

        user_info = Users.query.get(session['user_id'])

        if request.method == 'POST':
            pl_id = request.form.get('parking_lot')
            vn = request.form.get('vehicle_number', '').strip().upper()

            if not pl_id or not vn:
                flash('Please fill all the fields', 'warning')
                return redirect(url_for('user_dashboard'))

            vn_pattern = r'^[A-Z]{2}[0-9]{2}[A-Z]{2}[0-9]{4}$'
            if not re.match(vn_pattern, vn):
                flash('Vehicle number format is incorrect. Use this format: AB01CD1234', 'warning')
                return redirect(url_for('user_dashboard'))

            pl = Parking.query.get(pl_id)
            ps = ParkingSpot.query.filter_by(parking_id=pl.parking_id, parkingspot_status='A').order_by(ParkingSpot.parkingspot_spot_number.asc()).first()

            if not ps:
                flash('No spots are available in the selected parking lot', 'warning')
                return redirect(url_for('user_dashboard'))

            ps_booking = Booking(user_id=user_info.users_id, spot_id=ps.parkingspot_id, start_time=datetime.now(), end_time=datetime.now(), status='O', vehicle_number=vn, parking_cost=float(pl.parking_price))
            ps.parkingspot_status = 'O'
            db.session.add(ps_booking)
            db.session.commit()

            flash('Spot is booked!', 'info')
            return redirect(url_for('user_dashboard'))

        parking_info = Parking.query.all()
        parking_ab = Booking.query.filter_by(user_id=user_info.users_id, status='O').first()
        parking_tb = Booking.query.filter_by(user_id=user_info.users_id).count()
        current_time = datetime.now()

        return render_template('user_dashboard.html', user_info=user_info, parking_info=parking_info, parking_ab=parking_ab, parking_tb=parking_tb, current_time=current_time)
    
    #Routing for editing profile of the user
    @app.route('/edit_profile', methods=['GET', 'POST'])
    def edit_profile():
        if 'user_id' not in session:
            return redirect(url_for('login'))

        user_info = Users.query.get(session['user_id'])

        if request.method == 'POST':
            edit_fn = request.form['full_name'].strip()
            edit_ad = request.form['user_address'].strip()
            edit_pc = request.form['pin_code'].strip()

            if not edit_fn or not edit_ad or not edit_pc:
                flash('All fields are need to be filled.', 'warning')
                return redirect(url_for('edit_profile'))

            if not re.fullmatch(r'\d{6}', edit_pc):
                flash('Pincode should be exactly 6 digits.', 'warning')
                return redirect(url_for('edit_profile'))

            user_info.full_name = edit_fn
            user_info.user_address = edit_ad
            user_info.pin_code = edit_pc

            db.session.commit()
            flash('Profile has been updated.', 'info')
            return redirect(url_for('user_dashboard'))

        return render_template('edit_profile.html', user_info=user_info)
    
    #Routing for releasing the parking spot of the user
    @app.route('/release_parking', methods=['POST'])
    def release_parking():
        if session.get('username') is None:
            return redirect(url_for('login'))

        user_info = Users.query.filter_by(users_name=session['username']).first()
        booking_info = Booking.query.filter_by(user_id=user_info.users_id, status='O').first()

        if booking_info:
            booking_info.end_time = datetime.now()
            booking_info.status = 'R'
            booking_info.booking_spot.parkingspot_status = 'A'
            db.session.commit()
            flash('Parking spot has been released.', 'info')
        else:
            flash('You do not have any active booking.', 'warning')

        return redirect(url_for('user_dashboard'))

    #Routing for managing users by admin
    @app.route('/manage_users')
    def manage_users():
        if session.get('username') != 'admin':
            return redirect(url_for('login'))
        user_info = Users.query.filter(Users.users_name != 'admin').all()
        return render_template('manage_users.html', user_info=user_info)

    #Routing for deleting a user by admin
    @app.route('/delete_user/<int:user_id>')
    def delete_user(user_id):
        if session.get('username') != 'admin':
            return redirect(url_for('login'))
        user_info = Users.query.get(user_id)
        if user_info:
            active_b = Booking.query.filter_by(user_id=user_id, status='O').first()
            if active_b:
                flash(f'Cannot delete {user_info.users_name} — as they have an active booking.', "warning")
                return redirect(url_for('manage_users'))
            
            db.session.delete(user_info)
            db.session.commit()
            flash(f'{user_info.users_name} has been removed.', "info")
        return redirect(url_for('manage_users'))
    
    #Routing for managing parking lots by admin
    @app.route('/manage_parking', methods=['GET', 'POST'])
    def manage_parking():
        if session.get('username') != 'admin':
            return redirect(url_for('login'))

        if request.method == 'POST':
            lot_name = request.form['name'].strip()
            lot_address = request.form['address'].strip()
            lot_pc = request.form['pin_code'].strip()
            lot_price = request.form['price'].strip()
            lot_sc = request.form['number_of_spots'].strip()

            if not all([lot_name, lot_address, lot_pc, lot_price, lot_sc]):
                flash("All fields are needed to be filled.", "warning")
            elif not re.match(ALPHA_REGEX, lot_name):
                flash("Lot name must consists of alphabets and spaces only.", "warning")
            elif not re.match(ADDRESS_REGEX, lot_address):
                flash("Address must consists of alphabets, numbers and spaces only.", "warning")
            elif not lot_pc.isdigit() or len(lot_pc) != 6:
                flash("Pincode must be a 6-digit number.", "warning")
            elif not lot_price.isdigit() or int(lot_price) <= 0:
                flash("Price must be a positive number.", "warning")
            elif not lot_sc.isdigit() or int(lot_sc) <= 0:
                flash("Spots count must be a positive integer.", "warning")
            else:
                parking = Parking(location_name=lot_name, parking_address=lot_address, pin_code=lot_pc, parking_price=int(lot_price), number_of_spots=int(lot_sc))
                db.session.add(parking)
                try:
                    db.session.commit()

                    for i in range(1, parking.number_of_spots + 1):
                        ps = ParkingSpot(parking_id=parking.parking_id, parkingspot_spot_number=i, parkingspot_status='A')
                        db.session.add(ps)
                    db.session.commit()

                    flash("Parking lot is added.", "info")
                    return redirect(url_for('manage_parking'))

                except IntegrityError:
                    db.session.rollback()
                    flash(f'A lot with "{lot_name}" is already present. Please enter another name.', 'warning')

        parking_info = Parking.query.all()

        total_ps = 0
        occupied_ps = 0

        for pl in parking_info:
            for ps in pl.parking_spots:
                active_b = False
                for pb in ps.parkingspot_bookings:
                    if pb.status == 'O':
                        active_b = True
                        break 
                if active_b:
                    ps.parkingspot_status = 'O'
                else:
                    ps.parkingspot_status = 'A'

            total_ps += len(pl.parking_spots)
            occupied_ps += sum(1 for s in pl.parking_spots if s.parkingspot_status == 'O')

        return render_template('manage_parking.html', parking_info=parking_info, total_ps=total_ps, occupied_ps=occupied_ps)

    #Routing for deleting a parking lot by admin
    @app.route('/delete_parking/<int:parking_id>')
    def delete_parking(parking_id):
        if session.get('username') != 'admin':
            return redirect(url_for('login'))

        parking_info = Parking.query.get(parking_id)
        if parking_info:
            empty_spots = True

            for ps in parking_info.parking_spots:
                if ps.parkingspot_status != 'A':
                    empty_spots = False
                    break

            if empty_spots:
                db.session.delete(parking_info)
                db.session.commit()
                flash("Parking lot deleted successfully.", "info")
        return redirect(url_for('manage_parking'))

    #Routing for summary page of the admin
    @app.route("/summary")
    def parking_summary():
        if session.get('username') != 'admin':
            return redirect(url_for('login'))

        parking_info = Parking.query.all()
        booking_info = Booking.query.all()
        user_info = Users.query.filter(Users.users_name != 'admin').all()

        usage_info = []
        plot_img = None
        rc_plot = None
        ls_plot = None
        rev_plot = None
        op_chart = None

        # Parking Usage Chart
        if parking_info:
            for parking_lot in parking_info:
                occupied_lot = 0
                free_lot = 0
                for parking_spot in parking_lot.parking_spots:
                    if parking_spot.parkingspot_status == 'O':
                        occupied_lot += 1
                    elif parking_spot.parkingspot_status == 'A':
                        free_lot += 1
                usage_info.append((parking_lot.location_name, occupied_lot, free_lot))

            if usage_info:
                ch_label = []
                occupied_val = []
                free_val = []

                for element in usage_info:
                    ch_label.append(element[0])
                    occupied_val.append(element[1])
                    free_val.append(element[2])

                plot_pu, plot_ax_pu = plt.subplots()
                plot_ax_pu.bar(ch_label, occupied_val, label='Occupied', color='red')
                plot_ax_pu.bar(ch_label, free_val, bottom=occupied_val, label='Free', color='green')
                plot_ax_pu.set_xticks(range(len(ch_label)))
                plot_ax_pu.set_xticklabels(ch_label, rotation=45, ha='right')
                max_total = max([occ + free for occ, free in zip(occupied_val, free_val)])
                plot_ax_pu.set_yticks(range(0, max_total + 2))
                plot_ax_pu.set_title("Parking Lot Usage")
                plot_ax_pu.set_ylabel("Spots Count")
                plot_ax_pu.legend(loc='upper right', title='Parking lot status', fontsize='small')
                buffer_pu = io.BytesIO()
                plt.tight_layout()
                plot_pu.savefig(buffer_pu, format='png')
                buffer_pu.seek(0)
                plot_img = base64.b64encode(buffer_pu.getvalue()).decode()
                plt.close(plot_pu)

        # Users Per Region Chart
        if user_info:
            no_of_regions = defaultdict(int)
            for user in user_info:
                no_of_regions[user.pin_code] += 1

            if no_of_regions:
                plot_rc, plot_ax_rc = plt.subplots()
                plot_ax_rc.bar(no_of_regions.keys(), no_of_regions.values(), color='skyblue')
                plot_ax_rc.set_title("Users per Region (Pincode)")
                plot_ax_rc.set_ylabel("Users Count")
                buffer_rc = io.BytesIO()
                plt.tight_layout()
                plot_rc.savefig(buffer_rc, format='png')
                buffer_rc.seek(0)
                rc_plot = base64.b64encode(buffer_rc.getvalue()).decode()
                plt.close(plot_rc)

        # Lot Status Chart
        if parking_info:
            total_lot = 0
            active_lot = 0
            released_lot = 0

            for pl in parking_info:
                total_lot += len(pl.parking_spots)
                for ps in pl.parking_spots:
                    if ps.parkingspot_status == 'O':
                        active_lot += 1
                    elif ps.parkingspot_status == 'A':
                        released_lot += 1

            if total_lot > 0:
                plot_ls, plot_ax_ls = plt.subplots()
                plot_ax_ls.bar(["Total", "Occupied", "Free"], [total_lot, active_lot, released_lot], color=['blue', 'orange', 'green'])
                plot_ax_ls.set_title("Comparison of Parking Spots")
                buffer_ls = io.BytesIO()
                plt.tight_layout()
                plot_ls.savefig(buffer_ls, format='png')
                buffer_ls.seek(0)
                ls_plot = base64.b64encode(buffer_ls.getvalue()).decode()
                plt.close(plot_ls)

        # Revenue Chart
        if booking_info:
            revenue_lot_wise = defaultdict(float)
            for item in booking_info:
                bl = item.booking_spot.parkingspot_parking.location_name
                revenue_lot_wise[bl] += item.parking_cost

            if revenue_lot_wise:
                plot_rev, plot_ax_rev = plt.subplots()
                plot_ax_rev.bar(revenue_lot_wise.keys(), revenue_lot_wise.values(), color='purple')
                plot_ax_rev.set_title("Revenue generated per Parking Lot")
                plot_ax_rev.set_ylabel("Total Revenue")
                plot_ax_rev.set_xticklabels(revenue_lot_wise.keys(), rotation=45, ha='right')
                buffer_rev = io.BytesIO()
                plt.tight_layout()
                plot_rev.savefig(buffer_rev, format='png')
                buffer_rev.seek(0)
                rev_plot = base64.b64encode(buffer_rev.getvalue()).decode()
                plt.close(plot_rev)

        # Occupancy Pie Chart
        occupancy_lot_wise = {}
        for pl in parking_info:
            count = 0
            for sp in pl.parking_spots:
                if sp.parkingspot_status == 'O':
                    count += 1
            if count > 0:
                occupancy_lot_wise[pl.location_name] = count

        if occupancy_lot_wise:
            plot_op, plot_ax_op = plt.subplots()
            plot_ax_op.pie(occupancy_lot_wise.values(), labels=occupancy_lot_wise.keys(), autopct='%1.1f%%', startangle=140)
            plot_ax_op.set_title("Occupancy Proportion by Lot")
            buf_op = io.BytesIO()
            plt.tight_layout()
            plot_op.savefig(buf_op, format='png')
            buf_op.seek(0)
            op_chart = base64.b64encode(buf_op.getvalue()).decode()
            plt.close(plot_op)

        no_info = not any([usage_info, rc_plot, ls_plot, rev_plot, op_chart])

        return render_template("summary.html", usage_info=usage_info, plot_img=plot_img, rc_plot=rc_plot, ls_plot=ls_plot, rev_plot=rev_plot, op_chart=op_chart, no_info=no_info)

    #Routing for user summary page
    @app.route('/user_summary')
    def user_summary():
        if 'user_id' not in session:
            return redirect(url_for('login'))

        user_id = session['user_id']
        user_booking_data = (db.session.query(Booking).filter(Booking.user_id == user_id).order_by(Booking.start_time.desc()).all())
        user_summary_data = (db.session.query(Parking.location_name, Booking.status).select_from(Booking).join(ParkingSpot, Booking.spot_id == ParkingSpot.parkingspot_id).join(Parking, ParkingSpot.parking_id == Parking.parking_id).filter(Booking.user_id == user_id).all())
        user_summary = {}
        for parking_lot_name, parking_status in user_summary_data:
            if parking_lot_name not in user_summary:
                user_summary[parking_lot_name] = [0, 0]
            if parking_status == 'O':
                user_summary[parking_lot_name][0] += 1
            else:
                user_summary[parking_lot_name][1] += 1

        user_data = []
        for user_lot, (user_active_lot, user_completed_lot) in user_summary.items():
            user_data.append((user_lot, user_active_lot, user_completed_lot))

        lot_labels = []
        active_counts = []
        completed_counts = []

        for user_lot, user_active_lot, user_completed_lot in user_data:
            lot_labels.append(user_lot)
            active_counts.append(user_active_lot)
            completed_counts.append(user_completed_lot)

        user_lot_plot, user_ax = plt.subplots()
        x = list(range(1, len(lot_labels) + 1))

        user_ax.bar(x, active_counts, label='Active', color='green')
        user_ax.bar(x, completed_counts, bottom=active_counts, label='Completed', color='gray')

        user_ax.set_xticks(x)
        user_ax.set_xticklabels(lot_labels, rotation=45, ha='right')
        max_total = 0
        for ac, cc in zip(active_counts, completed_counts):
            if ac + cc > max_total:
                max_total = ac + cc
        user_ax.set_yticks(range(0, max_total + 2))
        user_ax.set_ylabel('Bookings')
        user_ax.set_title('Your parking bookings lot wise')
        user_ax.legend()

        buffer_user = io.BytesIO()
        plt.tight_layout()
        plt.savefig(buffer_user, format='png')
        buffer_user.seek(0)
        user_plot = base64.b64encode(buffer_user.getvalue()).decode('utf-8')
        buffer_user.close()

        return render_template("user_summary.html", user_data=user_data, user_plot=user_plot, user_booking_data=user_booking_data)

    #Routing for editing parking lot by admin
    @app.route('/edit_parking/<int:parking_id>', methods=['POST'])
    def edit_parking_lot(parking_id):
        if session.get('username') != 'admin':
            return redirect(url_for('login'))

        parking_info = Parking.query.get_or_404(parking_id)

        el_name = request.form.get('name', '').strip()
        el_address = request.form.get('address', '').strip()
        el_pincode = request.form.get('pin_code', '').strip()
        el_price = request.form.get('price', '').strip()
        el_as = request.form.get('add_spots', type=int)
        el_ds = request.form.getlist('delete_spots')

        if not all([el_name, el_address, el_pincode, el_price]):
            flash("All fields are needed to be filled.", "warning")
            return redirect(url_for('manage_parking'))
        if not re.match(ALPHA_REGEX, el_name):
            flash("Lot name must consists of alphabets and spaces only.", "warning")
            return redirect(url_for('manage_parking'))
        if not re.match(ADDRESS_REGEX, el_address):
            flash("Address must consists of alphabets, numbers and spaces only.", "warning")
            return redirect(url_for('manage_parking'))
        if not el_pincode.isdigit() or len(el_pincode) != 6:
            flash("Pincode must be a 6-digit number.", "warning")
            return redirect(url_for('manage_parking'))
        if not el_price.isdigit() or int(el_price) <= 0:
            flash("Price must be a positive number.", "warning")
            return redirect(url_for('manage_parking'))

        # syncing status of parking spots
        for ps in parking_info.parking_spots:
            active_b = Booking.query.filter_by(spot_id=ps.parkingspot_id, status='O').first()
            if not active_b and ps.parkingspot_status == 'O':
                ps.parkingspot_status = 'A'

        # checking if any spot is occupied
        ps_o = any(ps.parkingspot_status == 'O' for ps in parking_info.parking_spots)

        # Updating details of the parking lot
        parking_info.location_name = el_name
        parking_info.parking_address = el_address
        parking_info.pin_code = el_pincode
        parking_info.parking_price = int(el_price)

        # Deleting selected spots; which are not occupied
        for ps_id in el_ds:
            if ps_id.strip().isdigit():
                ps = ParkingSpot.query.get(int(ps_id))
                if ps and ps.parking_id == parking_info.parking_id:
                    active_b = Booking.query.filter_by(spot_id=ps.parkingspot_id, status='O').first()
                    if not active_b:
                        db.session.delete(ps)

        db.session.flush()

        # If needed, add new spots
        if el_as and el_as > 0:
            current_no = {ps.parkingspot_spot_number for ps in parking_info.parking_spots}
            next_no = 1
            added = 0
            while added < el_as:
                if next_no not in current_no:
                    new_ps = ParkingSpot(parking_id=parking_info.parking_id, parkingspot_spot_number=next_no, parkingspot_status='A')
                    db.session.add(new_ps)
                    current_no.add(next_no)
                    added += 1
                next_no += 1

        db.session.flush()

        # Updating count of spots
        parking_info.number_of_spots = len(parking_info.parking_spots)

        db.session.commit()
        flash("Parking lot is updated.", "info")
        return redirect(url_for('manage_parking'))
