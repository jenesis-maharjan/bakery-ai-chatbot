# ==========================================
# DATABASE CONNECTION AND OPERATIONS
# ==========================================

import mysql.connector
from mysql.connector import Error
import logging
from datetime import datetime

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def connect():
    """Create and return database connection"""
    try:
        return mysql.connector.connect(
            host="localhost",
            user="root",
            password="",
            database="bakery_db",
            port=3308
        )
    except Error as e:
        logger.error(f"Database connection failed: {e}")
        raise

def create_tables():
    """Create all necessary database tables if they don't exist"""
    conn = connect()
    cursor = conn.cursor()
    
    # ORDERS TABLE - Stores all customer orders
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS orders (
        id INT AUTO_INCREMENT PRIMARY KEY,
        customer_name VARCHAR(100) NOT NULL,
        total DECIMAL(10,2) NOT NULL,
        date DATETIME NOT NULL,
        address TEXT,
        phone VARCHAR(20),
        email VARCHAR(100),
        session_id VARCHAR(100),
        loyalty_points_earned INT DEFAULT 0,
        order_status VARCHAR(50) DEFAULT 'pending',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)
    
    # ORDER ITEMS TABLE - Items within each order
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS order_items (
        id INT AUTO_INCREMENT PRIMARY KEY,
        order_id INT NOT NULL,
        item_name VARCHAR(100) NOT NULL,
        quantity INT NOT NULL,
        price DECIMAL(10,2) NOT NULL,
        FOREIGN KEY (order_id) REFERENCES orders(id) ON DELETE CASCADE
    )
    """)
    
    # FEEDBACK TABLE - Customer feedback and ratings
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS feedback (
        id INT AUTO_INCREMENT PRIMARY KEY,
        session_id VARCHAR(100),
        rating INT,
        comment TEXT,
        created_at DATETIME
    )
    """)
    
    # CHAT LOGS TABLE - Store all conversations for analytics
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS chat_logs (
        id INT AUTO_INCREMENT PRIMARY KEY,
        session_id VARCHAR(100),
        user_message TEXT,
        bot_response TEXT,
        intent_detected VARCHAR(50),
        confidence FLOAT,
        timestamp DATETIME,
        INDEX idx_session (session_id),
        INDEX idx_timestamp (timestamp)
    )
    """)
    
    # CUSTOMERS TABLE - Simplified loyalty tracking
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS customers (
        id INT AUTO_INCREMENT PRIMARY KEY,
        email VARCHAR(100) UNIQUE NOT NULL,
        phone VARCHAR(20) UNIQUE NOT NULL,
        name VARCHAR(100) NOT NULL,
        loyalty_points INT DEFAULT 0,
        total_orders INT DEFAULT 0,
        total_spent DECIMAL(10,2) DEFAULT 0,
        current_tier VARCHAR(20) DEFAULT 'Bronze',
        last_order_date DATETIME,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        INDEX idx_email (email),
        INDEX idx_phone (phone)
    )
    """)
    
    # NEW: Learned patterns table for ML
    # query_hash = MD5 of the normalized user query, with a UNIQUE key.
    # This is what makes "ON DUPLICATE KEY UPDATE" in learning_engine.py
    # actually work — MySQL can't place a UNIQUE key directly on a TEXT
    # column, so without this hash column every logged interaction was
    # silently inserting a brand-new row instead of reinforcing the
    # existing pattern's times_encountered/confidence.
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS learned_patterns (
        id INT AUTO_INCREMENT PRIMARY KEY,
        query_hash CHAR(32) NOT NULL,
        user_query TEXT,
        detected_intent VARCHAR(50),
        confidence FLOAT,
        was_correct BOOLEAN,
        corrected_intent VARCHAR(50),
        times_encountered INT DEFAULT 1,
        last_seen DATETIME,
        UNIQUE KEY uq_query_hash (query_hash),
        INDEX idx_confidence (confidence)
    )
    """)

    # Migration safety net: if the table already existed from before this
    # fix (without query_hash), add the column/index on an existing DB
    # instead of requiring a manual drop/recreate.
    try:
        cursor.execute("SHOW COLUMNS FROM learned_patterns LIKE 'query_hash'")
        if not cursor.fetchone():
            cursor.execute("ALTER TABLE learned_patterns ADD COLUMN query_hash CHAR(32) NOT NULL DEFAULT '' AFTER id")
            cursor.execute("UPDATE learned_patterns SET query_hash = MD5(LOWER(TRIM(user_query))) WHERE query_hash = ''")
            cursor.execute("ALTER TABLE learned_patterns ADD UNIQUE KEY uq_query_hash (query_hash)")
    except Error as mig_err:
        logger.warning(f"learned_patterns migration skipped: {mig_err}")
    
    conn.commit()
    cursor.close()
    conn.close()
    logger.info("✅ All tables created successfully!")
    print("\n📊 Tables created/verified:")
    print("  • orders")
    print("  • order_items")
    print("  • feedback")
    print("  • chat_logs")
    print("  • customers")
    print("  • learned_patterns (NEW)")

def save_chat_log(session_id, user_message, bot_response, intent, confidence):
    """Save chat conversation to database"""
    try:
        conn = connect()
        cursor = conn.cursor()
        
        cursor.execute(
            """INSERT INTO chat_logs 
            (session_id, user_message, bot_response, intent_detected, confidence, timestamp) 
            VALUES (%s, %s, %s, %s, %s, %s)""",
            (session_id, user_message, bot_response, intent, confidence, datetime.now())
        )
        conn.commit()
        cursor.close()
        conn.close()
        return True
    except Exception as e:
        logger.error(f"Failed to save chat log: {e}")
        return False

def save_feedback(session_id, rating, comment):
    """Save customer feedback to database"""
    try:
        conn = connect()
        cursor = conn.cursor()
        cursor.execute(
            """INSERT INTO feedback (session_id, rating, comment, created_at) 
            VALUES (%s, %s, %s, %s)""",
            (session_id, rating, comment, datetime.now())
        )
        conn.commit()
        cursor.close()
        conn.close()
        return True
    except Exception as e:
        logger.error(f"Failed to save feedback: {e}")
        return False

def get_customer_by_email(email):
    """Get customer details by email address"""
    try:
        conn = connect()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM customers WHERE email = %s", (email,))
        customer = cursor.fetchone()
        conn.close()
        return customer
    except Exception as e:
        logger.error(f"Failed to get customer: {e}")
        return None

def get_customer_by_phone(phone):
    """Get customer details by phone number"""
    try:
        conn = connect()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM customers WHERE phone = %s", (phone,))
        customer = cursor.fetchone()
        conn.close()
        return customer
    except Exception as e:
        logger.error(f"Failed to get customer: {e}")
        return None

def create_or_update_customer(email, phone, name, points_earned, order_total):
    """Create new customer or update existing with loyalty points"""
    try:
        conn = connect()
        cursor = conn.cursor()
        
        # Check if customer exists
        cursor.execute("SELECT id, loyalty_points, total_orders, total_spent FROM customers WHERE email = %s", (email,))
        existing = cursor.fetchone()
        
        if existing:
            # Update existing customer
            customer_id = existing[0]
            new_points = existing[1] + points_earned
            total_orders = existing[2] + 1
            total_spent = existing[3] + order_total
            
            # Determine tier based on total orders
            if total_orders >= 10:
                new_tier = "Platinum"
            elif total_orders >= 5:
                new_tier = "Gold"
            elif total_orders >= 3:
                new_tier = "Silver"
            else:
                new_tier = "Bronze"
            
            cursor.execute("""
                UPDATE customers 
                SET loyalty_points = %s, total_orders = %s, total_spent = %s, 
                    current_tier = %s, last_order_date = %s
                WHERE id = %s
            """, (new_points, total_orders, total_spent, new_tier, datetime.now(), customer_id))
            
            tier_message = f" ({new_tier} tier)"
            
        else:
            # Create new customer
            cursor.execute("""
                INSERT INTO customers (email, phone, name, loyalty_points, total_orders, total_spent, current_tier, last_order_date)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """, (email, phone, name, points_earned, 1, order_total, "Bronze", datetime.now()))
            customer_id = cursor.lastrowid
            tier_message = " (Bronze tier)"
        
        conn.commit()
        conn.close()
        return customer_id, tier_message
        
    except Exception as e:
        logger.error(f"Failed to create/update customer: {e}")
        return None, ""

def get_loyalty_info(email):
    """Get loyalty points and tier info for a customer"""
    try:
        conn = connect()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT loyalty_points, current_tier, total_orders, total_spent FROM customers WHERE email = %s", (email,))
        customer = cursor.fetchone()
        conn.close()
        return customer
    except Exception as e:
        logger.error(f"Failed to get loyalty info: {e}")
        return None

def get_top_customers(limit=10):
    """Get top customers by loyalty points"""
    try:
        conn = connect()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT name, email, loyalty_points, current_tier, total_orders, total_spent
            FROM customers 
            ORDER BY loyalty_points DESC 
            LIMIT %s
        """, (limit,))
        customers = cursor.fetchall()
        conn.close()
        return customers
    except Exception as e:
        logger.error(f"Failed to get top customers: {e}")
        return []