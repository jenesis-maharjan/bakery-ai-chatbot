# ==========================================
# ADMIN DASHBOARD - Analytics & Reports
# UPDATED: Date filtering, Rs. currency
# ==========================================

from flask import Blueprint, render_template, jsonify, session, request, redirect, url_for, Response
from functools import wraps
from datetime import datetime, timedelta
import database
import io
import csv
import pandas as pd
import json

admin_bp = Blueprint('admin', __name__, url_prefix='/admin')
ADMIN_PASSWORD = "bakery123"

def require_admin(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if session.get('admin_logged_in'):
            return f(*args, **kwargs)
        if request.path.startswith('/admin/api/'):
            return jsonify({"error": "Admin access required"}), 401
        return redirect(url_for('admin.login_page'))
    return decorated_function

@admin_bp.route('/login')
def login_page():
    if session.get('admin_logged_in'):
        return redirect(url_for('admin.dashboard'))
    return render_template('admin_login.html')

@admin_bp.route('/login', methods=['POST'])
def admin_login():
    try:
        data = request.get_json()
        if not data:
            return jsonify({"success": False}), 400
        if data.get('password') == ADMIN_PASSWORD:
            session['admin_logged_in'] = True
            session.permanent = True
            return jsonify({"success": True})
        return jsonify({"success": False}), 401
    except Exception:
        return jsonify({"success": False}), 500

@admin_bp.route('/logout')
def admin_logout():
    session.pop('admin_logged_in', None)
    return redirect(url_for('admin.login_page'))

@admin_bp.route('/dashboard')
@require_admin
def dashboard():
    return render_template('admin_dashboard.html')


# ==========================================
# API STATS - WITH DATE RANGE FILTERING
# ==========================================

@admin_bp.route('/api/stats')
@require_admin
def get_stats():
    try:
        # Get date range from query parameters
        start_date = request.args.get('start_date')
        end_date = request.args.get('end_date')
        period = request.args.get('period', 'week')  # day, week, month, custom
        
        conn = database.connect()
        cursor = conn.cursor(dictionary=True)
        
        # Determine date range
        today = datetime.now().date()
        
        if period == 'day':
            start_date = today
            end_date = today
        elif period == 'week':
            start_date = today - timedelta(days=7)
            end_date = today
        elif period == 'month':
            start_date = today - timedelta(days=30)
            end_date = today
        elif period == 'custom' and start_date and end_date:
            start_date = datetime.strptime(start_date, '%Y-%m-%d').date()
            end_date = datetime.strptime(end_date, '%Y-%m-%d').date()
        else:
            start_date = today - timedelta(days=7)
            end_date = today
        
        # Get filtered daily orders
        cursor.execute("""
            SELECT DATE(date) as day, COUNT(*) as orders, COALESCE(SUM(total), 0) as revenue
            FROM orders
            WHERE DATE(date) BETWEEN %s AND %s
            GROUP BY DATE(date)
            ORDER BY day ASC
        """, (start_date, end_date))
        daily_chart = cursor.fetchall()
        
        # Get filtered summary
        cursor.execute("""
            SELECT 
                COALESCE(SUM(total), 0) as revenue,
                COUNT(*) as orders,
                COALESCE(AVG(total), 0) as avg_order_value
            FROM orders
            WHERE DATE(date) BETWEEN %s AND %s
        """, (start_date, end_date))
        summary = cursor.fetchone()
        
        # Top selling items (all time or filtered)
        cursor.execute("""
            SELECT item_name, SUM(quantity) as total_sold
            FROM order_items oi
            JOIN orders o ON o.id = oi.order_id
            WHERE DATE(o.date) BETWEEN %s AND %s
            GROUP BY item_name
            ORDER BY total_sold DESC
            LIMIT 10
        """, (start_date, end_date))
        top_items = cursor.fetchall()
        
        # Customer loyalty stats
        cursor.execute("""
            SELECT current_tier, COUNT(*) as count
            FROM customers
            GROUP BY current_tier
        """)
        tier_stats = cursor.fetchall()
        
        # Bot performance
        cursor.execute("""
            SELECT COUNT(*) as total_chats, COALESCE(AVG(confidence), 0) as avg_confidence,
                   COUNT(DISTINCT session_id) as unique_sessions
            FROM chat_logs
            WHERE timestamp >= DATE_SUB(NOW(), INTERVAL 7 DAY)
        """)
        bot_stats = cursor.fetchone()
        
        # Recent orders with status
        cursor.execute("""
            SELECT id, customer_name, total, date, order_status, email, phone
            FROM orders
            ORDER BY date DESC
            LIMIT 50
        """)
        recent_orders = cursor.fetchall()
        
        conn.close()
        
        return jsonify({
            'summary': {
                'revenue': float(summary['revenue']) if summary else 0,
                'orders': summary['orders'] if summary else 0,
                'avg_order_value': float(summary['avg_order_value']) if summary else 0,
                'start_date': str(start_date),
                'end_date': str(end_date)
            },
            'daily_chart': [{'day': str(d['day']), 'revenue': float(d['revenue']), 'orders': d['orders']} for d in daily_chart],
            'top_items': top_items or [],
            'tier_stats': tier_stats or [],
            'bot_stats': bot_stats or {'total_chats': 0, 'avg_confidence': 0, 'unique_sessions': 0},
            'total_customers': sum(t['count'] for t in tier_stats) if tier_stats else 0,
            'recent_orders': recent_orders or []
        })
    except Exception as e:
        print(f"Stats error: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500


# ==========================================
# ORDER MANAGEMENT
# ==========================================

@admin_bp.route('/api/orders/<int:order_id>/status', methods=['PUT'])
@require_admin
def update_order_status(order_id):
    try:
        data = request.get_json()
        new_status = data.get('status')
        if new_status not in ['pending', 'delivered', 'cancelled']:
            return jsonify({'error': 'Invalid status'}), 400
        
        conn = database.connect()
        cursor = conn.cursor()
        cursor.execute("UPDATE orders SET order_status = %s WHERE id = %s", (new_status, order_id))
        conn.commit()
        conn.close()
        
        return jsonify({'success': True, 'status': new_status})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@admin_bp.route('/api/orders/<int:order_id>/bill')
@require_admin
def get_order_bill(order_id):
    try:
        conn = database.connect()
        cursor = conn.cursor(dictionary=True)
        
        cursor.execute("SELECT * FROM orders WHERE id = %s", (order_id,))
        order = cursor.fetchone()
        
        if not order:
            return jsonify({'error': 'Order not found'}), 404
        
        cursor.execute("SELECT * FROM order_items WHERE order_id = %s", (order_id,))
        items = cursor.fetchall()
        conn.close()
        
        return jsonify({
            'order': order,
            'items': items,
            'total': float(order['total'])
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ==========================================
# EXPORT FUNCTIONS - UPDATED with Rs. currency
# ==========================================

@admin_bp.route('/api/export/customers/<format>')
@require_admin
def export_customers(format):
    try:
        conn = database.connect()
        query = """
            SELECT id, name, email, phone, loyalty_points, current_tier, 
                   total_orders, total_spent, last_order_date
            FROM customers ORDER BY total_spent DESC
        """
        df = pd.read_sql(query, conn)
        conn.close()
        
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        
        if format == 'csv':
            output = io.StringIO()
            df.to_csv(output, index=False)
            output.seek(0)
            return Response(output.getvalue(), mimetype='text/csv',
                          headers={'Content-Disposition': f'attachment; filename=customers_{timestamp}.csv'})
        elif format == 'excel':
            output = io.BytesIO()
            with pd.ExcelWriter(output, engine='openpyxl') as writer:
                df.to_excel(writer, sheet_name='Customers', index=False)
            output.seek(0)
            return Response(output.getvalue(), mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                          headers={'Content-Disposition': f'attachment; filename=customers_{timestamp}.xlsx'})
        return jsonify({'error': 'Invalid format'}), 400
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@admin_bp.route('/api/export/orders/<format>')
@require_admin
def export_orders(format):
    try:
        conn = database.connect()
        query = """
            SELECT o.id, o.customer_name, o.email, o.phone, o.address, 
                   o.total, o.date, o.order_status, oi.item_name, oi.quantity, oi.price
            FROM orders o JOIN order_items oi ON o.id = oi.order_id
            ORDER BY o.date DESC
        """
        df = pd.read_sql(query, conn)
        conn.close()
        
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        
        if format == 'csv':
            output = io.StringIO()
            df.to_csv(output, index=False)
            output.seek(0)
            return Response(output.getvalue(), mimetype='text/csv',
                          headers={'Content-Disposition': f'attachment; filename=orders_{timestamp}.csv'})
        elif format == 'excel':
            output = io.BytesIO()
            with pd.ExcelWriter(output, engine='openpyxl') as writer:
                df.to_excel(writer, sheet_name='Orders', index=False)
            output.seek(0)
            return Response(output.getvalue(), mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                          headers={'Content-Disposition': f'attachment; filename=orders_{timestamp}.xlsx'})
        return jsonify({'error': 'Invalid format'}), 400
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ==========================================
# CHAT LOGS
# ==========================================

# ==========================================
# AI MODULE STATS - Collaborative Filtering & Q-Learning
# NEW: gives the admin dashboard visibility into the two AI
# modules that previously had no reporting surface at all.
# ==========================================

@admin_bp.route('/api/ai-stats')
@require_admin
def get_ai_stats():
    try:
        # Imported lazily to avoid a circular import at module load time
        # (admin_routes is imported by app.py before `engine` exists).
        from app import engine, learning_engine

        cf_stats = engine.cf.get_stats() if engine.cf else {'has_data': False, 'status': 'CF not initialized'}
        top_pairs = engine.cf.get_top_item_pairs(limit=10) if engine.cf else []
        popular_items = engine.cf.get_popular_items(limit=5) if engine.cf else []
        weekly_report = learning_engine.get_weekly_improvement_report()

        return jsonify({
            'collaborative_filtering': {
                'stats': cf_stats,
                'top_item_pairs': top_pairs,
                'popular_items': popular_items
            },
            'q_learning': {
                'weekly_report': weekly_report
            }
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@admin_bp.route('/api/q-learning/reward-history')
@require_admin
def get_reward_history():
    """Timeline of individual reward events (chat / checkout / feedback),
    including the resulting Q-value at each step — this is the direct
    evidence that reward is flowing and Q-values are moving."""
    try:
        from app import learning_engine
        limit = request.args.get('limit', 50, type=int)
        history = learning_engine.get_reward_history(limit=limit)
        return jsonify({'history': history, 'count': len(history)})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@admin_bp.route('/api/q-learning/q-table')
@require_admin
def get_q_table():
    """Current in-memory Q-table (state -> action -> value), sorted by
    magnitude. Resets on server restart by design (it's the live table,
    not the persisted log) — reward-history is the durable record."""
    try:
        from app import learning_engine
        limit = request.args.get('limit', 30, type=int)
        snapshot = learning_engine.get_q_table_snapshot(limit=limit)
        return jsonify({'q_table': snapshot, 'count': len(snapshot)})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@admin_bp.route('/api/ai-stats/refresh-cf', methods=['POST'])
@require_admin
def refresh_cf():
    try:
        from app import engine
        if not engine.cf:
            return jsonify({'success': False, 'error': 'CF engine not initialized'}), 400
        success = engine.cf.refresh()
        return jsonify({'success': success, 'stats': engine.cf.get_stats()})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@admin_bp.route('/api/logs')
@require_admin
def get_logs():
    try:
        limit = request.args.get('limit', 100, type=int)
        conn = database.connect()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT id, session_id, user_message, bot_response, intent_detected, confidence, timestamp
            FROM chat_logs ORDER BY timestamp DESC LIMIT %s
        """, (limit,))
        logs = cursor.fetchall()
        conn.close()
        return jsonify({'logs': logs})
    except Exception as e:
        return jsonify({'error': str(e)}), 500