
import streamlit as st
import pandas as pd
import qrcode
import io
import re
import hmac
import secrets
import smtplib
import ssl

from datetime import datetime
from urllib.parse import quote
from uuid import uuid4
from email.message import EmailMessage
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

# Email configuration
EMAIL_ADDRESS = st.secrets.get("EMAIL_ADDRESS", "")
EMAIL_APP_PASSWORD = st.secrets.get("EMAIL_APP_PASSWORD", "")

supabase = create_client(SUPABASE_URL, SUPABASE_KEY)


# ---------------- DESIGN / CSS ----------------

st.markdown("""
<style>

@import url('https://fonts.googleapis.com/css2?family=Barlow+Condensed:wght@600;700;800&display=swap');

.stApp {
    background: #071b19;
    color: white;
}

/* Headings */

h1, h2, h3 {
    font-family: 'Barlow Condensed', sans-serif;
    color: white;
}

/* Hero section */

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

/* Registration fee cards */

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

/* Buttons */

.stButton button {
    background: #d9ed83;
    color: #10251b;
    font-weight: bold;
}

/* FORM LABELS - WHITE */

.stApp [data-testid="stWidgetLabel"],
.stApp [data-testid="stWidgetLabel"] p,
.stApp label,
.stApp .stMarkdown p {
    color: #ffffff !important;
    font-weight: 600;
}

/* Input text */

.stTextInput input,
.stNumberInput input,
.stTextArea textarea {
    color: #ffffff !important;
}

/* Dropdown text */

.stSelectbox div[data-baseweb="select"] * {
    color: #ffffff !important;
}

/* Dropdown options */

div[data-baseweb="popover"] ul,
div[data-baseweb="popover"] li {
    color: #ffffff !important;
}

/* Checkbox labels */

.stCheckbox label,
.stCheckbox label p {
    color: #ffffff !important;
}

/* File uploader */

.stFileUploader label,
.stFileUploader section,
.stFileUploader section * {
    color: #ffffff !important;
}

/* Number input buttons */

.stNumberInput button {
    color: #ffffff !important;
}

/* Radio buttons */

.stRadio label,
.stRadio label p {
    color: #ffffff !important;
}

/* Sidebar */

section[data-testid="stSidebar"] {
    background: #092c23;
}

section[data-testid="stSidebar"] * {
    color: #ffffff;
}

/* Info and warning text */

.stAlert p {
    color: white !important;
}

/* Mobile responsive styling */

@media screen and (max-width: 768px) {

    .hero {
        padding: 20px 10px;
    }

    .hero h1 {
        font-size: 42px;
    }

    .hero h2 {
        font-size: 22px;
    }

    .hero p {
        font-size: 15px;
    }

    .price {
        padding: 12px 5px;
    }

    .price h2 {
        font-size: 25px;
    }

    .price h3 {
        font-size: 18px;
    }

    .stApp [data-testid="stWidgetLabel"],
    .stApp [data-testid="stWidgetLabel"] p,
    .stApp label {
        color: #ffffff !important;
        font-size: 14px !important;
    }

}

</style>
""", unsafe_allow_html=True)


# ---------------- HERO SECTION ----------------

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

    if not registration_id:
        return None

    result = (
        supabase.table("registrations")
        .select("*")
        .eq("registration_id", registration_id)
        .limit(1)
        .execute()
    )

    return result.data[0] if result.data else None


# ---------------- PDF RECEIPT ----------------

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

    jersey_number = player.get("jersey_number")

    if jersey_number is None:
        jersey_number = ""

    fields = [
        ("Registration ID", player["registration_id"]),
        ("Player Name", player["full_name"]),
        ("Age", player.get("age", "")),
        ("Gender", player.get("gender", "")),
        ("Category", player["category"]),
        ("Playing Role", player["playing_role"]),
        ("Batting Style", player.get("batting_style") or ""),
        ("Bowling Style", player.get("bowling_style") or ""),
        ("Jersey Size", player.get("jersey_size") or ""),
        ("Jersey Number", jersey_number),
        ("Registration Fee", f"Rs. {player['amount']}"),
        ("UPI Reference", player.get("utr") or ""),
        ("Payment Status", "PAID / VERIFIED"),
    ]

    y = height - 200

    for label, value in fields:

        pdf.setFont("Helvetica-Bold", 10)
        pdf.drawString(65, y, label)

        pdf.setFont("Helvetica", 10)
        pdf.drawString(220, y, str(value)[:60])

        y -= 23

    qr = generate_ticket_qr(player["registration_id"])

    pdf.drawImage(
        ImageReader(io.BytesIO(qr)),
        width - 190,
        80,
        width=110,
        height=110
    )

    pdf.setFont("Helvetica", 9)
    pdf.drawString(
        65, 100,
        "Please show your QR code at tournament check-in."
    )

    pdf.save()
    buffer.seek(0)

    return buffer.getvalue()


# ---------------- EMAIL CONFIRMATION ----------------

def send_confirmation_email(player):

    if not EMAIL_ADDRESS or not EMAIL_APP_PASSWORD:
        raise ValueError(
            "Email settings are missing from Streamlit Secrets."
        )

    message = EmailMessage()

    registration_id = player["registration_id"]

    message["Subject"] = (
        f"ANPL 2.0 Registration Confirmed - {registration_id}"
    )

    message["From"] = f"ANPL 2.0 <{EMAIL_ADDRESS}>"
    message["To"] = player["email"]

    jersey_number = player.get("jersey_number")

    if jersey_number is None:
        jersey_number = "Not specified"

    email_body = f"""
Hello {player['full_name']},

Congratulations!

Your payment has been successfully verified.

Your ANPL 2.0 player registration is now CONFIRMED.

PLAYER REGISTRATION DETAILS
---------------------------

Registration ID: {registration_id}
Player Name: {player['full_name']}
Age: {player.get('age', '')}
Gender: {player.get('gender', '')}
Category: {player['category']}
Playing Role: {player['playing_role']}
Batting Style: {player.get('batting_style') or 'Not specified'}
Bowling Style: {player.get('bowling_style') or 'Not specified'}
Jersey Size: {player.get('jersey_size') or 'Not specified'}
Jersey Number: {jersey_number}

PAYMENT DETAILS
---------------

Registration Fee: Rs. {player['amount']}
UPI Reference: {player.get('utr') or 'Not available'}
Payment Status: PAID / VERIFIED

Your Player QR Code and Registration Receipt
are attached to this email.

Please keep your Registration ID and QR code safe.
Show your QR code during tournament check-in.

Thank you for registering with ANPL 2.0!

Regards,
ANPL 2.0 Organising Team
Anant Nagar Premier League
"""

    message.set_content(email_body)

    # Attach player QR code

    qr_data = generate_ticket_qr(registration_id)

    message.add_attachment(
        qr_data,
        maintype="image",
        subtype="png",
        filename=f"{registration_id}_QR.png"
    )

    # Attach PDF receipt

    receipt_data = generate_receipt(player)

    message.add_attachment(
        receipt_data,
        maintype="application",
        subtype="pdf",
        filename=f"{registration_id}_receipt.pdf"
    )

    context = ssl.create_default_context()

    with smtplib.SMTP_SSL(
        "smtp.gmail.com",
        465,
        context=context,
        timeout=30
    ) as server:

        server.login(
            EMAIL_ADDRESS,
            EMAIL_APP_PASSWORD
        )

        server.send_message(message)


# ---------------- PAGE NAVIGATION ----------------

page = st.sidebar.radio(
    "ANPL 2.0 MENU",
    ["Player Registration", "Admin Dashboard"]
)


# ==================================================
# PLAYER REGISTRATION
# ==================================================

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
            f'<p>Age 1–{KIDS_MAX_AGE}</p></div>',
            unsafe_allow_html=True
        )

    # Recover registration from URL

    registration_id = st.query_params.get("registration_id")

    player = get_player(registration_id) if registration_id else None

    if registration_id and not player:
        st.query_params.clear()
        registration_id = None

    # ---------------- REGISTRATION FORM ----------------

    if not player:

        st.markdown("---")
        st.subheader("Player Registration Form")

        category = st.selectbox(
            "Category",
            ["Men", "Women", "Kids"],
            index=None,
            placeholder="Select Category"
        )

        # Automatic gender selection

        if category == "Men":

            gender = "Men"
            st.info("Gender: Men")

        elif category == "Women":

            gender = "Women"
            st.info("Gender: Women")

        elif category == "Kids":

            gender = st.selectbox(
                "Gender",
                ["Male", "Female"],
                index=None,
                placeholder="Select Gender"
            )

        else:

            gender = None

        with st.form("registration_form"):

            col1, col2 = st.columns(2)

            with col1:

                name = st.text_input(
                    "Full Name",
                    placeholder="Enter full name"
                )

                email = st.text_input(
                    "Email",
                    placeholder="Enter email address"
                )

                mobile = st.text_input(
                    "Mobile Number",
                    placeholder="Enter mobile number"
                )

                age = st.number_input(
                    "Age",
                    min_value=1,
                    max_value=100,
                    value=None,
                    step=1,
                    placeholder="Enter age"
                )

            with col2:

                role = st.selectbox(
                    "Playing Role",
                    [
                        "Batsman",
                        "Bowler",
                        "All-rounder",
                        "Wicketkeeper"
                    ],
                    index=None,
                    placeholder="Select Playing Role"
                )

                batting = st.selectbox(
                    "Batting Style",
                    [
                        "Right-hand",
                        "Left-hand"
                    ],
                    index=None,
                    placeholder="Select Batting Style"
                )

            bowling = st.selectbox(
                "Bowling Style",
                [
                    # "Right-arm fast",
                    # "Left-arm fast",
                    # "Right-arm medium",
                    # "Left-arm medium",
                    "Off-spin",
                    "Leg-spin",
                    # "Left-arm orthodox",
                    # "Left-arm chinaman",
                    "Other",
                    "Not applicable"
                ],
                index=None,
                placeholder="Select Bowling Style"
            )

            col3, col4 = st.columns(2)

            with col3:

                jersey_size = st.selectbox(
                    "Jersey Size",
                    [
                        "XS",
                        "S",
                        "M",
                        "L",
                        "XL",
                        "2XL",
                        "3XL",
                        "4XL"
                    ],
                    index=None,
                    placeholder="Select Jersey Size"
                )

            with col4:

                jersey_number = st.number_input(
                    "Preferred Jersey Number",
                    min_value=0,
                    max_value=99,
                    value=None,
                    step=1,
                    placeholder="Enter jersey number (optional)"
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

        # ---------------- FORM VALIDATION ----------------

        if submit:

            errors = []

            if not category:
                errors.append("Please select a category.")

            if category == "Kids" and not gender:
                errors.append("Please select gender for Kids.")

            if age is None:
                errors.append("Please enter the player's age.")

            if not name.strip():
                errors.append("Enter player name.")

            if not re.fullmatch(
                r"[^@\s]+@[^@\s]+\.[^@\s]+",
                email.strip()
            ):
                errors.append("Enter a valid email.")

            if not re.fullmatch(r"[6-9]\d{9}", mobile.strip()):
                errors.append("Enter a valid Indian mobile number.")

            if age is not None and category == "Kids" and age > KIDS_MAX_AGE:
                errors.append(
                    f"Kids category is only for players aged {KIDS_MAX_AGE} or below."
                )

            if age is not None and category in ["Men", "Women"] and age <= KIDS_MAX_AGE:
                errors.append(
                    f"Players aged {KIDS_MAX_AGE} or below must select Kids category."
                )

            if not role:
                errors.append("Please select playing role.")

            if not batting:
                errors.append("Please select batting style.")

            if not bowling:
                errors.append("Please select bowling style.")

            if not jersey_size:
                errors.append("Please select jersey size.")

            if not photo:
                errors.append("Upload a player photo.")

            elif photo.size > 5 * 1024 * 1024:
                errors.append("Photo must be below 5 MB.")

            if not declaration:
                errors.append("Please accept the declaration.")

            if category == "Kids" and not guardian:
                errors.append("Parent/guardian consent is required.")

            # Display validation errors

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

                    player_data = {
                        "registration_id": registration_id,
                        "full_name": name.strip(),
                        "email": email.strip().lower(),
                        "mobile": mobile.strip(),
                        "age": int(age),
                        "category": category,
                        "gender": gender,
                        "playing_role": role,
                        "batting_style": batting,
                        "bowling_style": bowling,
                        "jersey_size": jersey_size,
                        "jersey_number": (
                            int(jersey_number)
                            if jersey_number is not None
                            else None
                        ),
                        "photo_path": photo_path,
                        "amount": amount,
                        "payment_status": "pending"
                    }

                    supabase.table("registrations").insert(
                        player_data
                    ).execute()

                    st.query_params["registration_id"] = registration_id

                    st.success("Registration successfully created!")

                    st.rerun()

                except Exception as error:

                    st.error("Registration could not be completed.")
                    st.caption(str(error)[:250])

    # ---------------- PAYMENT / RECOVERY ----------------

    else:

        registration_id = player["registration_id"]

        st.markdown("---")
        st.subheader("Your Registration Details")

        st.success(
            "Your registration is saved. You do not need to fill the form again."
        )

        st.write("Registration ID:", registration_id)
        st.write("Player Name:", player["full_name"])
        st.write("Age:", player.get("age", ""))
        st.write("Gender:", player.get("gender", ""))
        st.write("Category:", player["category"])
        st.write("Playing Role:", player["playing_role"])

        st.write(
            "Batting Style:",
            player.get("batting_style") or "Not specified"
        )

        st.write(
            "Bowling Style:",
            player.get("bowling_style") or "Not specified"
        )

        st.write(
            "Jersey Size:",
            player.get("jersey_size") or "Not specified"
        )

        st.write(
            "Jersey Number:",
            player.get("jersey_number")
            if player.get("jersey_number") is not None
            else "Not specified"
        )

        st.markdown("---")
        st.subheader("Payment Information")

        if player["payment_status"] == "paid":

            st.success(
                "Payment verified! Your registration is confirmed."
            )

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

            if player.get("confirmation_email_sent", False):

                st.success(
                    "Your confirmation email has been sent."
                )

            else:

                st.info(
                    "Your payment is confirmed. Your email confirmation is being processed by the admin."
                )

        else:

            st.write("Amount:", f"₹{player['amount']}")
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
                "After payment, return to this page and submit your UPI transaction reference number."
            )

            with st.form("utr_form"):

                utr = st.text_input(
                    "UPI Transaction Reference / UTR",
                    value=player.get("utr") or ""
                )

                submit_utr = st.form_submit_button(
                    "SUBMIT PAYMENT REFERENCE"
                )

            if submit_utr:

                if len(utr.strip()) < 8:

                    st.error("Enter a valid UPI reference number.")

                else:

                    try:

                        supabase.table("registrations").update({
                            "utr": utr.strip(),
                            "payment_status": "submitted"
                        }).eq(
                            "registration_id", registration_id
                        ).execute()

                        st.success(
                            "Payment reference submitted. Awaiting admin verification."
                        )

                        st.rerun()

                    except Exception as error:

                        st.error("Could not submit payment reference.")
                        st.caption(str(error)[:250])

            if player["payment_status"] == "submitted":

                st.warning(
                    "Your payment reference has been submitted and is awaiting admin verification."
                )

        st.markdown("---")

        if st.button("START A NEW REGISTRATION"):

            st.query_params.clear()
            st.rerun()


# ==================================================
# ADMIN DASHBOARD
# ==================================================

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

            paid = int(
                (df["payment_status"] == "paid").sum()
            )

            pending = int(
                (df["payment_status"] == "pending").sum()
            )

            submitted = int(
                (df["payment_status"] == "submitted").sum()
            )

            collection = int(
                df.loc[
                    df["payment_status"] == "paid",
                    "amount"
                ].sum()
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
                st.write("Email:", player["email"])
                st.write("Amount:", f"₹{player['amount']}")
                st.write(
                    "UPI UTR:",
                    player.get("utr") or "Not submitted"
                )
                st.write("Status:", player["payment_status"])

                st.warning(
                    "Check your bank or UPI account statement before approving."
                )

                # APPROVE PAYMENT

                if player["payment_status"] != "paid":

                    if st.button("APPROVE PAYMENT / MARK PAID"):

                        if not player.get("utr"):

                            st.error("No UTR submitted.")

                        else:

                            try:

                                # Mark payment as paid

                                supabase.table("registrations").update({
                                    "payment_status": "paid"
                                }).eq(
                                    "registration_id", selected
                                ).execute()

                                player = get_player(selected)

                                st.success(
                                    "Payment successfully approved."
                                )

                                # Send confirmation email

                                try:

                                    send_confirmation_email(player)

                                    supabase.table("registrations").update({
                                        "confirmation_email_sent": True
                                    }).eq(
                                        "registration_id", selected
                                    ).execute()

                                    st.success(
                                        "Confirmation email sent successfully!"
                                    )

                                except Exception as email_error:

                                    st.warning(
                                        "Payment approved, but confirmation email could not be sent."
                                    )

                                    st.caption(str(email_error)[:250])

                                st.rerun()

                            except Exception as error:

                                st.error("Could not approve payment.")
                                st.caption(str(error)[:250])

                # PAID PLAYER DETAILS

                player = get_player(selected)

                if player and player["payment_status"] == "paid":

                    st.success("Payment Status: PAID / VERIFIED")

                    ticket = generate_ticket_qr(selected)

                    st.image(
                        ticket,
                        width=160,
                        caption="Player Entry QR"
                    )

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

                    # EMAIL STATUS AND RETRY

                    if player.get("confirmation_email_sent", False):

                        st.success(
                            "Confirmation email sent successfully."
                        )

                    else:

                        st.warning(
                            "Confirmation email has not been sent."
                        )

                        if st.button("RETRY CONFIRMATION EMAIL"):

                            try:

                                send_confirmation_email(player)

                                supabase.table("registrations").update({
                                    "confirmation_email_sent": True
                                }).eq(
                                    "registration_id", selected
                                ).execute()

                                st.success(
                                    "Confirmation email sent successfully!"
                                )

                                st.rerun()

                            except Exception as error:

                                st.error("Email could not be sent.")
                                st.caption(str(error)[:250])

        else:

            st.info("No registrations available yet.")


# ---------------- FOOTER ----------------

st.markdown("---")

st.caption(
    "ANPL 2.0 | ANANT NAGAR PREMIER LEAGUE"
)
