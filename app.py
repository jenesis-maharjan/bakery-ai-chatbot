# ==========================================
# BAKERY CHATBOT - MAIN APPLICATION
# COMPLETE WORKING VERSION WITH RS. CURRENCY
# ==========================================

from flask import Flask, render_template, request, jsonify, session, send_file
from sbert_engine import SBERTIntentEngine, calculate_discount
from bakery import Bakery
import database
import uuid
from conversation_memory import ConversationMemory
from learning_engine import SmartLearningEngine
from admin_routes import admin_bp
import io
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from datetime import datetime

# Initialize Flask app
app = Flask(__name__)
app.secret_key = 'your-super-secret-key-change-this-123456789'

# Register admin blueprint for dashboard
app.register_blueprint(admin_bp)

# Store active bakery sessions in memory
bakery_sessions = {}

print("\n" + "="*50)
print("🍰 Starting Bakery Chatbot...")
print("="*50)

# Initialize AI Engine
print("\n📡 Loading AI Engine...")
engine = SBERTIntentEngine()
print("✅ AI Engine Ready!")

# Initialize Database
print("\n💾 Setting up Database...")
database.create_tables()
print("✅ Database Ready!")

# Initialize Learning Engine for AI improvements
learning_engine = SmartLearningEngine(database.connect())
conversation_memory = ConversationMemory()

# Attach the learning engine so the Q-learned response style can actually
# influence get_response()'s fallback copy (see sbert_engine.py fix).
engine.learning_engine = learning_engine

print("\n🧠 Learning Engine Ready!")
print("="*50)


# ==========================================
# HOME ROUTE - Main Chat Page
# ==========================================
@app.route("/")
def home():
    """Render the main chat interface"""
    if 'session_id' not in session:
        session['session_id'] = str(uuid.uuid4())
        bakery_sessions[session['session_id']] = Bakery(session_id=session['session_id'])
        print(f"\n🆕 New session created: {session['session_id'][:20]}...")
    
    return render_template("index.html")


# ==========================================
# CHAT API ROUTE - Process User Messages
# ==========================================
@app.route("/chat", methods=["POST"])
def chat():
    """Handle chat messages from user and return AI response"""
    try:
        data = request.get_json()
        user_message = data.get("message", "").strip()
        
        if not user_message:
            return jsonify({"reply": "❌ Please enter a message"})
        
        if 'session_id' not in session:
            session['session_id'] = str(uuid.uuid4())
        
        session_id = session['session_id']
        
        if session_id not in bakery_sessions:
            bakery_sessions[session_id] = Bakery(session_id=session_id)
        
        bakery = bakery_sessions[session_id]
        
        print(f"\n💬 Session: {session_id[:20]}...")
        print(f"👤 User: {user_message}")
        
        # Get AI response (REMOVED .replace('<br>', '\n') as requested)
        bot_reply = engine.get_response(user_message, bakery)
        
        print(f"🤖 Bot: {bot_reply[:100]}...")
        
        # Store conversation for learning
        conversation_memory.add_interaction(
            session_id=session_id,
            user_message=user_message,
            bot_response=bot_reply,
            intent=engine.last_intent or "unknown",
            confidence=engine.last_confidence or 0.5
        )

        # Log every turn to the Q-learning engine, not just checkout.
        # Previously log_interaction_outcome() was only ever called with
        # user_completed_order=True (at checkout) or on a <=2-star review —
        # the Q-table never saw the "order not completed yet" case for
        # ordinary chat turns, so it had no negative signal to learn
        # against and the reward comparison in _update_q_value() was moot.
        learning_engine.log_interaction_outcome(
            session_id=session_id,
            user_message=user_message,
            bot_response=bot_reply,
            intent=engine.last_intent or "unknown",
            confidence=engine.last_confidence or 0.5,
            user_completed_order=False,
            source="chat"
        )
        
        # Save to database for analytics
        database.save_chat_log(
            session_id=session_id,
            user_message=user_message,
            bot_response=bot_reply[:500],
            intent=engine.last_intent or "unknown",
            confidence=engine.last_confidence or 0.8
        )
        
        return jsonify({
            "reply": bot_reply,
            "session_id": session_id
        })
        
    except Exception as e:
        print(f"❌ Error: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify({"reply": f"⚠️ Server error: {str(e)}"})


# ==========================================
# CHECKOUT ROUTE - Process Order
# ==========================================
@app.route("/checkout", methods=["POST"])
def checkout():
    """Handle order checkout with loyalty points"""
    try:
        data = request.get_json()
        name = data.get("name")
        email = data.get("email")
        phone = data.get("phone")
        address = data.get("address")
        
        if not all([name, email, phone, address]):
            return jsonify({"reply": "❌ Please provide name, email, address, and phone number"})
        
        session_id = session.get('session_id')
        if not session_id or session_id not in bakery_sessions:
            return jsonify({"reply": "❌ No active order found"})
        
        bakery = bakery_sessions[session_id]
        
        if not bakery.cart:
            return jsonify({"reply": "❌ Your cart is empty! Add items before checkout."})
        
        learning_engine.log_interaction_outcome(
            session_id=session_id,
            user_message="checkout",
            bot_response="Order placed",
            intent="checkout",
            confidence=0.9,
            user_completed_order=True,
            source="checkout"
        )
        
        result = bakery.save_order(name, email, phone, address)
        
        bakery_sessions[session_id] = Bakery(session_id=session_id)
        
        # Keep collaborative filtering current: every completed order changes
        # the co-purchase pattern the CF matrix is built from. Without this,
        # cf.refresh() is defined but never called anywhere, so recommendations
        # stay frozen at whatever data existed when the server started.
        if engine.cf:
            try:
                engine.cf.refresh()
            except Exception as cf_err:
                print(f"⚠️ CF refresh failed (non-fatal): {cf_err}")
        
        print(f"\n✅ Order placed for {name} ({email})")
        
        return jsonify({"reply": result})
        
    except Exception as e:
        print(f"❌ Checkout error: {str(e)}")
        return jsonify({"reply": f"❌ Checkout error: {str(e)}"})


# ==========================================
# LOYALTY CHECK ROUTE
# ==========================================
@app.route("/check_loyalty", methods=["POST"])
def check_loyalty():
    """Check customer loyalty points by email"""
    try:
        data = request.get_json()
        email = data.get("email")
        
        if not email:
            return jsonify({"found": False})
        
        customer = database.get_customer_by_email(email)
        
        if customer:
            return jsonify({
                "found": True,
                "name": customer['name'],
                "points": customer['loyalty_points'],
                "tier": customer['current_tier'],
                "orders": customer['total_orders'],
                "spent": float(customer['total_spent'])
            })
        else:
            return jsonify({"found": False})
            
    except Exception as e:
        print(f"Error checking loyalty: {e}")
        return jsonify({"found": False})


# ==========================================
# FEEDBACK ROUTE
# ==========================================
@app.route("/feedback", methods=["POST"])
def feedback():
    """Submit customer feedback"""
    try:
        data = request.get_json()
        rating = data.get("rating")
        comment = data.get("comment")
        session_id = session.get('session_id')
        
        database.save_feedback(session_id, rating, comment)
        
        # BUG FIX: only bad ratings (<=2) were ever logged as a reward
        # event. A 5-star review — arguably the strongest positive signal
        # in the whole app — was silently discarded and never reached the
        # Q-table. Now both directions register; a 3-star stays neutral
        # and intentionally isn't logged (no clear positive/negative signal).
        if rating <= 2:
            learning_engine.log_interaction_outcome(
                session_id=session_id,
                user_message="feedback",
                bot_response="",
                intent="feedback",
                confidence=0.5,
                user_completed_order=False,
                source="feedback"
            )
        elif rating >= 4:
            learning_engine.log_interaction_outcome(
                session_id=session_id,
                user_message="feedback",
                bot_response="",
                intent="feedback",
                confidence=0.9,
                user_completed_order=True,
                source="feedback"
            )
        
        if rating >= 4:
            reply = "🎉 Thank you for your wonderful feedback! We're thrilled you enjoyed our bakery! 🌟\n\n💡 Share your experience with friends and earn loyalty points!"
        elif rating == 3:
            reply = "🙏 Thank you for your honest feedback! We'll work hard to make your next experience even better! 🍰"
        else:
            reply = "😟 We're sorry to hear about your experience. Our team will contact you shortly to make things right! 📞"
        
        return jsonify({"reply": reply})
        
    except Exception as e:
        return jsonify({"reply": f"❌ Error: {str(e)}"})


# ==========================================
# GET CART ROUTE - UPDATED with calculate_discount
# ==========================================
@app.route("/get_cart", methods=["GET"])
def get_cart():
    """Get current cart contents with discounts applied"""
    session_id = session.get('session_id')
    if session_id and session_id in bakery_sessions:
        bakery = bakery_sessions[session_id]
        
        cart_items = []
        subtotal = 0
        
        for item in bakery.cart:
            item_total = item["qty"] * item["price"]
            subtotal += item_total
            cart_items.append({
                "name": item["item"].replace("_", " ").title(),
                "qty": item["qty"],
                "price": item["price"],
                "total": item_total
            })
        
        # Use the shared calculate_discount function
        subtotal, discount, tax, discount_message = calculate_discount(bakery.cart, bakery.customer_tier)
        final_total = subtotal - discount + tax
        
        return jsonify({
            "cart": cart_items,
            "subtotal": round(subtotal, 2),
            "discount": round(discount, 2),
            "discount_message": discount_message,
            "tax": round(tax, 2),
            "total": round(final_total, 2),
            "item_count": len(bakery.cart)
        })
    
    return jsonify({
        "cart": [], 
        "subtotal": 0, 
        "discount": 0, 
        "discount_message": "",
        "tax": 0, 
        "total": 0, 
        "item_count": 0
    })


# ==========================================
# CLEAR CART ROUTE
# ==========================================
@app.route("/clear_cart", methods=["POST"])
def clear_cart():
    """Clear current cart"""
    session_id = session.get('session_id')
    if session_id and session_id in bakery_sessions:
        bakery_sessions[session_id] = Bakery(session_id=session_id)
        return jsonify({"reply": "🛒 Cart cleared successfully!"})
    return jsonify({"reply": "No active cart found"})


# ==========================================
# PDF BILL GENERATION - UPDATED with Rs. currency
# ==========================================
@app.route("/generate_bill_pdf/<int:order_id>")
def generate_bill_pdf(order_id):
    """Generate PDF bill for an order"""
    try:
        conn = database.connect()
        cursor = conn.cursor(dictionary=True)
        
        cursor.execute("SELECT * FROM orders WHERE id = %s", (order_id,))
        order = cursor.fetchone()
        
        if not order:
            return "Order not found", 404
        
        cursor.execute("SELECT * FROM order_items WHERE order_id = %s", (order_id,))
        items = cursor.fetchall()
        conn.close()
        
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=letter)
        styles = getSampleStyleSheet()
        elements = []
        
        title_style = ParagraphStyle('CustomTitle', parent=styles['Heading1'], 
                                     fontSize=24, textColor=colors.HexColor('#8B4513'), alignment=1)
        elements.append(Paragraph("🍰 BAKERY BOT - ORDER BILL", title_style))
        elements.append(Spacer(1, 20))
        
        elements.append(Paragraph(f"<b>Order ID:</b> #{order['id']}", styles['Normal']))
        elements.append(Paragraph(f"<b>Customer:</b> {order['customer_name']}", styles['Normal']))
        elements.append(Paragraph(f"<b>Email:</b> {order['email']}", styles['Normal']))
        elements.append(Paragraph(f"<b>Phone:</b> {order['phone']}", styles['Normal']))
        elements.append(Paragraph(f"<b>Address:</b> {order['address']}", styles['Normal']))
        elements.append(Paragraph(f"<b>Date:</b> {order['date'].strftime('%Y-%m-%d %H:%M')}", styles['Normal']))
        elements.append(Paragraph(f"<b>Status:</b> {order['order_status'].upper()}", styles['Normal']))
        elements.append(Spacer(1, 20))
        
        table_data = [["Item", "Quantity", "Price (Rs.)", "Total (Rs.)"]]
        for item in items:
            total = item['quantity'] * item['price']
            table_data.append([
                item['item_name'].replace('_', ' ').title(),
                str(item['quantity']),
                f"Rs.{item['price']:.2f}",
                f"Rs.{total:.2f}"
            ])
        
        table = Table(table_data, colWidths=[200, 80, 80, 80])
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#8B4513')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('GRID', (0, 0), (-1, -1), 1, colors.black),
        ]))
        elements.append(table)
        elements.append(Spacer(1, 20))
        
        elements.append(Paragraph(f"<b>Grand Total:</b> Rs.{order['total']:.2f}", styles['Normal']))
        elements.append(Spacer(1, 10))
        elements.append(Paragraph("Thank you for choosing Bakery Bot! 🍰", styles['Normal']))
        
        doc.build(elements)
        buffer.seek(0)
        
        return send_file(buffer, mimetype='application/pdf', as_attachment=True,
                        download_name=f"order_bill_{order_id}.pdf")
    except Exception as e:
        return f"Error generating PDF: {e}", 500


# ==========================================
# VIEW LOGS ROUTE
# ==========================================
@app.route("/view_logs")
def view_logs():
    """View chat logs (simple admin panel)"""
    try:
        conn = database.connect()
        cursor = conn.cursor(dictionary=True)
        
        cursor.execute("""
            SELECT id, session_id, user_message, bot_response, 
                   intent_detected, timestamp
            FROM chat_logs 
            ORDER BY timestamp DESC 
            LIMIT 50
        """)
        
        logs = cursor.fetchall()
        conn.close()
        
        html = """
        <!DOCTYPE html>
        <html>
        <head>
            <title>Chat Logs - Bakery Bot</title>
            <style>
                body { font-family: Arial, sans-serif; margin: 20px; background: #f5f5f5; }
                h1 { color: #8B4513; }
                .log-container { max-width: 1200px; margin: 0 auto; }
                .log-entry { 
                    background: white; 
                    margin: 10px 0; 
                    padding: 15px; 
                    border-radius: 8px; 
                    border-left: 4px solid #8B4513;
                }
                .user-msg { background: #e3f2fd; padding: 10px; margin: 5px 0; border-radius: 5px; }
                .bot-msg { background: #f3e5f5; padding: 10px; margin: 5px 0; border-radius: 5px; }
                .intent { display: inline-block; background: #4CAF50; color: white; padding: 3px 8px; border-radius: 3px; font-size: 11px; }
            </style>
        </head>
        <body>
            <div class="log-container">
                <h1>🍰 Bakery Bot - Chat Logs</h1>
                <p>Last 50 conversations</p>
        """
        
        for log in logs:
            html += f"""
                <div class="log-entry">
                    <div class="user-msg">
                        <strong>👤 User:</strong> {log['user_message']}
                    </div>
                    <div class="bot-msg">
                        <strong>🤖 Bot:</strong> {log['bot_response'][:200]}...
                    </div>
                    <div>
                        <span class="intent">🎯 {log['intent_detected']}</span>
                        <span style="font-size:11px; color:#999;"> 📅 {log['timestamp']}</span>
                    </div>
                </div>
            """
        
        html += "</div></body></html>"
        return html
        
    except Exception as e:
        return f"Error viewing logs: {e}"


# ==========================================
# MAIN ENTRY POINT
# ==========================================
if __name__ == "__main__":
    print("\n" + "="*50)
    print("🚀 SERVER STARTING...")
    print("="*50)
    print("\n📍 Access the application:")
    print("   🌐 Main Chat: http://127.0.0.1:5000")
    print("   📊 Admin Dashboard: http://127.0.0.1:5000/admin/dashboard")
    print("   📋 View Logs: http://127.0.0.1:5000/view_logs")
    print("\n🔐 Admin Password: bakery123")
    print("\n" + "="*50)
    print("✅ Ready for conversations!")
    print("="*50 + "\n")
    
    app.run(debug=True, host="127.0.0.1", port=5000)