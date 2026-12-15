
import streamlit as st
import pandas as pd
import qrcode
import io
import re
import hmac
import secrets

from datetime import date, datetime
from urllib.parse import quote
from uuid import uuid4
from supabase import create_client
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader


st.set_page_config(
    page_title="ANPL 2.0",
    page_icon="🏏",
    layout="wide"
)

# ---------------- CONFIGURATION ----------------

SUPABASE_URL = st.secrets["SUPABASE_URL"]
SUPABASE_KEY = st.secrets["SUPABASE_SERVICE_ROLE_KEY"]

UPI_ID = st.secrets["UPI_ID"]
PAYEE_NAME = st.secrets.get("PAYEE_NAME", "ANPL 2.0")
ADMIN_PASSWORD = st.secrets["ADMIN_PASSWORD"]

KIDS_MAX_AGE = int(st.secrets.get("KIDS_MAX_AGE", 11))

supabase = create_client(SUPABASE_URL, SUPABASE_KEY)


# ---------------- DESIGN ----------------

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Barlow+Condensed:wght@600;700;800&display=swap');

.stApp {
    background: #071b19;
    color: white;
}

h1, h2, h3 {
    font-family: 'Barlow Condensed', sans-serif;
}

.hero {
    background: linear-gradient(120deg,#092c23,#17503b);
    padding: 35px;
    border-radius: 18px;
    border: 1px solid #47765a;
    text-align: center;
}

.hero h1 {
    font-size: 65px;
    color: #e0f28a;
    margin-bottom: 0;
}

.hero p {
    font-size: 19px;
    color: white;
}

.price {
    background: #10352a;
    padding: 20px;
    border-radius: 12px;
    text-align: center;
    border: 1px solid #47765a;
}

.price h2 {
    color: #e0f28a;
}

.stButton button {
    background: #d9ed83;
    color: #10251b;
    font-weight: bold;
}
</style>
""", unsafe_allow_html=True)


st.markdown("""
<div class="hero">
    <h1>ANPL 2.0</h1>
    <h2>ANANT NAGAR PREMIER LEAGUE</h2>
    <p>PLAY BIG. DREAM BIGGER.</p>
    <p>PLAYER REGISTRATION PORTAL</p>
</div>
""", unsafe_allow_html=True)


# ---------------- HELPER FUNCTIONS ----------------

def generate_registration_id():
    return (
        "ANPL-"
        + datetime.now().strftime("%y%m%d")
        + "-"
        + secrets.token_hex(3).upper()
    )


def generate_upi_qr(registration_id, amount):

    upi_url = (
        f"upi://pay?"
        f"pa={quote(UPI_ID)}"
        f"&pn={quote(PAYEE_NAME)}"
        f"&am={amount}"
        f"&cu=INR"
        f"&tn={quote('ANPL 2.0 ' + registration_id)}"
    )

    qr = qrcode.make(upi_url)

    image = io.BytesIO()
    qr.save(image, format="PNG")
    image.seek(0)

    return image.getvalue(), upi_url


def generate_ticket_qr(registration_id):

    qr = qrcode.make(registration_id)

    image = io.BytesIO()
    qr.save(image, format="PNG")
    image.seek(0)

    return image.getvalue()


def upload_photo(photo, registration_id):

    extension = photo.name.rsplit(".", 1)[-1].lower()

    path = f"{registration_id}/{uuid4().hex}.{extension}"

    supabase.storage.from_("anpl-player-photos").upload(
        path,
        photo.getvalue(),
        file_options={
            "content-type": photo.type,
            "upsert": "false"
        }
    )

    return path


def get_player(registration_id):

    result = (
        supabase.table("registrations")
        .select("*")
        .eq("registration_id", registration_id)
        .limit(1)
        .execute()
    )

    return result.data[0] if result.data else None


def generate_receipt(player):

    buffer = io.BytesIO()

    pdf = canvas.Canvas(buffer, pagesize=A4)

    width, height = A4

    pdf.setFont("Helvetica-Bold", 24)
    pdf.drawString(60, height - 70, "ANPL 2.0")

    pdf.setFont("Helvetica", 13)
    pdf.drawString(
        60, height - 95,
        "ANANT NAGAR PREMIER LEAGUE"
    )

    pdf.line(60, height - 115, width - 60, height - 115)

    pdf.setFont("Helvetica-Bold", 16)
    pdf.drawString(
        60, height - 150,
        "PLAYER REGISTRATION RECEIPT"
    )

    fields = [
        ("Registration ID", player["registration_id"]),
        ("Player Name", player["full_name"]),
        ("Category", player["category"]),
        ("Playing Role", player["playing_role"]),
        ("Registration Fee", f"Rs. {player['amount']}"),
        ("UPI Reference", player.get("utr", "")),
        ("Payment Status", "PAID / VERIFIED"),
    ]

    y = height - 200

    for label, value in fields:

        pdf.setFont("Helvetica-Bold", 11)
        pdf.drawString(65, y, label)

        pdf.setFont("Helvetica", 11)
        pdf.drawString(220, y, str(value)[:60])

        y -= 30

    qr = generate_ticket_qr(player["registration_id"])

    pdf.drawImage(
        ImageReader(io.BytesIO(qr)),
        width - 190,
        100,
        width=110,
        height=110
    )

    pdf.setFont("Helvetica", 9)
    pdf.drawString(
        65, 120,
        "Please show your QR code at tournament check-in."
    )

    pdf.save()

    buffer.seek(0)

    return buffer.getvalue()


# ---------------- REGISTRATION PAGE ----------------

page = st.sidebar.radio(
    "ANPL 2.0 MENU",
    ["Player Registration", "Admin Dashboard"]
)


if page == "Player Registration":

    st.subheader("Registration Fees")

    col1, col2, col3 = st.columns(3)

    with col1:
        st.markdown(
            '<div class="price"><h3>MEN</h3><h2>₹800</h2></div>',
            unsafe_allow_html=True
        )

    with col2:
        st.markdown(
            '<div class="price"><h3>WOMEN</h3><h2>₹800</h2></div>',
            unsafe_allow_html=True
        )

    with col3:
        st.markdown(
            f'<div class="price"><h3>KIDS</h3><h2>₹600</h2>'
            f'<p>Age 0–{KIDS_MAX_AGE}</p></div>',
            unsafe_allow_html=True
        )

    st.markdown("---")
    st.subheader("Player Registration Form")

    with st.form("registration_form"):

        col1, col2 = st.columns(2)

        with col1:

            name = st.text_input("Full Name")
            email = st.text_input("Email")
            mobile = st.text_input("Mobile Number")
            dob = st.date_input(
                "Date of Birth",
                min_value=date(1940, 1, 1),
                max_value=date.today(),
                value=date(2000, 1, 1)
            )

        with col2:

            category = st.selectbox(
                "Category",
                ["Men", "Women", "Kids"]
            )

            gender = st.selectbox(
                "Gender",
                ["Male", "Female", "Other"]
            )

            role = st.selectbox(
                "Playing Role",
                [
                    "Batsman",
                    "Bowler",
                    "All-rounder",
                    "Wicketkeeper"
                ]
            )

            batting = st.selectbox(
                "Batting Style",
                ["Right-hand", "Left-hand", "Not specified"]
            )

        photo = st.file_uploader(
            "Upload Player Photo",
            type=["jpg", "jpeg", "png"]
        )

        declaration = st.checkbox(
            "I confirm that the information provided is correct."
        )

        guardian = st.checkbox(
            "Parent/guardian consent provided (required for Kids)."
        )

        submit = st.form_submit_button(
            "REGISTER PLAYER"
        )

    if submit:

        errors = []

        age = (date.today() - dob).days // 365

        if not name.strip():
            errors.append("Enter player name.")

        if not re.fullmatch(
            r"[^@\s]+@[^@\s]+\.[^@\s]+",
            email.strip()
        ):
            errors.append("Enter a valid email.")

        if not re.fullmatch(r"[6-9]\d{9}", mobile.strip()):
            errors.append("Enter a valid Indian mobile number.")

        if category == "Kids" and age > KIDS_MAX_AGE:
            errors.append("Player does not qualify for Kids category.")

        if category != "Kids" and age <= KIDS_MAX_AGE:
            errors.append("Select Kids category for this age.")

        if not photo:
            errors.append("Upload a player photo.")

        elif photo.size > 5 * 1024 * 1024:
            errors.append("Photo must be below 5 MB.")

        if not declaration:
            errors.append("Please accept the declaration.")

        if category == "Kids" and not guardian:
            errors.append("Parent/guardian consent is required.")

        if errors:

            for error in errors:
                st.error(error)

        else:

            try:

                registration_id = generate_registration_id()

                amount = 600 if category == "Kids" else 800

                photo_path = upload_photo(
                    photo,
                    registration_id
                )

                player = {
                    "registration_id": registration_id,
                    "full_name": name.strip(),
                    "email": email.strip().lower(),
                    "mobile": mobile.strip(),
                    "date_of_birth": dob.isoformat(),
                    "age": age,
                    "category": category,
                    "gender": gender,
                    "playing_role": role,
                    "batting_style": batting,
                    "photo_path": photo_path,
                    "amount": amount,
                    "payment_status": "pending"
                }

                supabase.table("registrations").insert(
                    player
                ).execute()

                st.session_state["registration_id"] = registration_id

                st.success(
                    f"Registration created: {registration_id}"
                )

            except Exception as error:

                st.error("Registration could not be completed.")
                st.caption(str(error)[:250])


    # ---------------- UPI PAYMENT SECTION ----------------

    registration_id = st.session_state.get("registration_id")

    if registration_id:

        player = get_player(registration_id)

        if player:

            st.markdown("---")
            st.subheader("Complete Your Registration Payment")

            st.write("Registration ID:", registration_id)

            st.write(
                "Amount:",
                f"₹{player['amount']}"
            )

            st.write("Payee:", PAYEE_NAME)
            st.write("UPI ID:", UPI_ID)

            upi_qr, upi_link = generate_upi_qr(
                registration_id,
                player["amount"]
            )

            st.image(
                upi_qr,
                width=250,
                caption="Scan using Google Pay, Paytm or any UPI app."
            )

            st.link_button(
                "PAY USING UPI APP",
                upi_link,
                use_container_width=True
            )

            st.info(
                "After payment, enter the UPI transaction reference "
                "number (UTR) below."
            )

            with st.form("utr_form"):

                utr = st.text_input(
                    "UPI Transaction Reference / UTR"
                )

                submit_utr = st.form_submit_button(
                    "SUBMIT PAYMENT REFERENCE"
                )

            if submit_utr:

                if len(utr.strip()) < 8:

                    st.error("Enter a valid UPI reference number.")

                else:

                    supabase.table("registrations").update({
                        "utr": utr.strip(),
                        "payment_status": "submitted"
                    }).eq(
                        "registration_id", registration_id
                    ).execute()

                    st.success(
                        "Payment reference submitted. "
                        "Awaiting admin verification."
                    )

            # Refresh the payment status from the database.
            player = get_player(registration_id)

            if player and player["payment_status"] == "paid":

                st.success("Payment verified! Registration confirmed.")

                ticket = generate_ticket_qr(registration_id)

                st.image(
                    ticket,
                    width=180,
                    caption="ANPL 2.0 Entry QR"
                )

                st.download_button(
                    "DOWNLOAD PLAYER QR",
                    ticket,
                    file_name=f"{registration_id}_QR.png"
                )

                st.download_button(
                    "DOWNLOAD PAYMENT RECEIPT",
                    generate_receipt(player),
                    file_name=f"{registration_id}_receipt.pdf"
                )


# ---------------- ADMIN DASHBOARD ----------------

elif page == "Admin Dashboard":

    st.subheader("ANPL 2.0 Admin Dashboard")

    if "admin_logged_in" not in st.session_state:
        st.session_state.admin_logged_in = False

    if not st.session_state.admin_logged_in:

        password = st.text_input(
            "Admin Password",
            type="password"
        )

        if st.button("LOGIN"):

            if hmac.compare_digest(password, ADMIN_PASSWORD):

                st.session_state.admin_logged_in = True
                st.rerun()

            else:
                st.error("Incorrect password.")

    else:

        if st.button("LOGOUT"):
            st.session_state.admin_logged_in = False
            st.rerun()

        records = (
            supabase.table("registrations")
            .select("*")
            .order("created_at", desc=True)
            .execute()
        )

        df = pd.DataFrame(records.data or [])

        if not df.empty:

            paid = int((df["payment_status"] == "paid").sum())
            pending = int((df["payment_status"] == "pending").sum())
            submitted = int((df["payment_status"] == "submitted").sum())

            collection = int(
                df.loc[df["payment_status"] == "paid", "amount"].sum()
            )

            a, b, c, d = st.columns(4)

            a.metric("Total Players", len(df))
            b.metric("Paid", paid)
            c.metric("Awaiting Verification", submitted + pending)
            d.metric("Collected", f"₹{collection:,}")

            search = st.text_input("Search players")

            status_filter = st.selectbox(
                "Payment Status",
                ["All", "pending", "submitted", "paid", "failed"]
            )

            view = df.copy()

            if status_filter != "All":

                view = view[
                    view["payment_status"] == status_filter
                ]

            if search:

                mask = view.astype(str).apply(
                    lambda col: col.str.contains(
                        search,
                        case=False,
                        na=False
                    )
                ).any(axis=1)

                view = view[mask]

            st.dataframe(
                view,
                use_container_width=True,
                hide_index=True
            )

            st.download_button(
                "EXPORT REGISTRATIONS CSV",
                view.to_csv(index=False).encode("utf-8-sig"),
                file_name="ANPL_2_registrations.csv"
            )

            st.markdown("---")
            st.subheader("Verify Player Payment")

            selected = st.selectbox(
                "Select Registration",
                df["registration_id"].tolist()
            )

            player = get_player(selected)

            if player:

                st.write("Player:", player["full_name"])
                st.write("Amount:", f"₹{player['amount']}")
                st.write("UPI UTR:", player.get("utr") or "Not submitted")
                st.write("Status:", player["payment_status"])

                st.warning(
                    "Check your bank or UPI account statement before approving."
                )

                if st.button("APPROVE PAYMENT / MARK PAID"):

                    if not player.get("utr"):

                        st.error("No UTR submitted.")

                    else:

                        supabase.table("registrations").update({
                            "payment_status": "paid"
                        }).eq(
                            "registration_id", selected
                        ).execute()

                        st.success("Payment approved.")
                        st.rerun()

                if player["payment_status"] == "paid":

                    ticket = generate_ticket_qr(selected)

                    st.image(ticket, width=160)

                    st.download_button(
                        "DOWNLOAD QR",
                        ticket,
                        file_name=f"{selected}_QR.png"
                    )

                    st.download_button(
                        "DOWNLOAD RECEIPT",
                        generate_receipt(player),
                        file_name=f"{selected}_receipt.pdf"
                    )

        else:

            st.info("No registrations available yet.")


st.markdown("---")
st.caption(
    "ANPL 2.0 | ANANT NAGAR PREMIER LEAGUE"
)
