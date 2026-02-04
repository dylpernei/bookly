import sqlite3

class BookOrderDatabase:
    def __init__(self, db_path='demo_conversations.db'):
        self.db_path = db_path
    
    def search_orders(self, **kwargs):
        """
        Search book orders by various criteria
        
        Supported parameters:
        - order_id: Specific order ID (BK-XXXXXXXX)
        - customer_email: Customer's email
        - status: Order status
        - tracking_number: Tracking number
        - book_title: Search by book title
        """
        
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        query = "SELECT * FROM orders WHERE 1=1"
        params = []
        
        if kwargs.get('order_id'):
            query += " AND order_id = ?"
            params.append(kwargs['order_id'])
        
        if kwargs.get('customer_email'):
            query += " AND LOWER(customer_email) = LOWER(?)"
            params.append(kwargs['customer_email'])
        
        if kwargs.get('status'):
            query += " AND LOWER(status) = LOWER(?)"
            params.append(kwargs['status'])
        
        if kwargs.get('tracking_number'):
            query += " AND tracking_number = ?"
            params.append(kwargs['tracking_number'])
        
        if kwargs.get('book_title'):
            # Search in product_name or order_items
            query += """ AND (
                LOWER(product_name) LIKE LOWER(?) 
                OR order_id IN (
                    SELECT order_id FROM order_items 
                    WHERE LOWER(item_name) LIKE LOWER(?)
                )
            )"""
            search_term = f"%{kwargs['book_title']}%"
            params.extend([search_term, search_term])
        
        cursor.execute(query, params)
        
        columns = [description[0] for description in cursor.description]
        results = []
        
        for row in cursor.fetchall():
            results.append(dict(zip(columns, row)))
        
        conn.close()
        return results
    
    def get_order_items(self, order_id):
        """Get all books in a specific order"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT item_name, quantity, price
            FROM order_items
            WHERE order_id = ?
        """, (order_id,))
        
        items = []
        for row in cursor.fetchall():
            items.append({
                'book_title': row[0],
                'quantity': row[1],
                'price': row[2]
            })
        
        conn.close()
        return items
    
    def format_order_for_display(self, order):
        """Format book order data for nice display"""
        
        if not order:
            return "No order found."
        
        # Get order items
        items = self.get_order_items(order['order_id'])
        
        result = f"""📦 Order Details
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Order Number: {order['order_id']}
Customer: {order['customer_name']}
Email: {order['customer_email']}
Order Date: {order['order_date']}

📚 Books Ordered:"""
        
        for item in items:
            result += f"\n  • {item['book_title']} (Qty: {item['quantity']}) - ${item['price']:.2f} each"
        
        result += f"""

💰 Order Total: ${order['total_amount']:.2f}
📍 Status: {order['status']}
"""
        
        if order['tracking_number']:
            result += f"🚚 Tracking: {order['tracking_number']}\n"
        
        result += f"📬 Shipping To: {order['shipping_address']}"
        
        return result

# Helper functions for agent integration
def search_order_by_id(order_id):
    """Search for a specific book order by ID"""
    db = BookOrderDatabase()
    
    # Handle case where user might not include BK- prefix
    if not order_id.startswith('BK-'):
        order_id = f'BK-{order_id}'
    
    results = db.search_orders(order_id=order_id)
    
    if not results:
        return f"❌ No order found with ID: {order_id}\n\nPlease check the order number and try again. Order numbers should be in format BK-XXXXXXXX."
    
    return db.format_order_for_display(results[0])

def search_orders_by_email(email):
    """Search for all book orders by customer email"""
    db = BookOrderDatabase()
    results = db.search_orders(customer_email=email)
    
    if not results:
        return f"❌ No orders found for email: {email}\n\nPlease verify the email address is correct."
    
    output = f"📧 Found {len(results)} order(s) for {email}:\n\n"
    
    for idx, order in enumerate(results, 1):
        items = db.get_order_items(order['order_id'])
        books_summary = ", ".join([item['book_title'] for item in items[:2]])
        if len(items) > 2:
            books_summary += f" + {len(items) - 2} more"
        
        output += f"{idx}. Order {order['order_id']}\n"
        output += f"   📚 {books_summary}\n"
        output += f"   📍 Status: {order['status']}\n"
        output += f"   💰 Total: ${order['total_amount']:.2f}\n"
        output += f"   📅 Date: {order['order_date']}\n\n"
    
    return output

def search_orders_by_status(status):
    """Search for book orders by status"""
    db = BookOrderDatabase()
    results = db.search_orders(status=status)
    
    if not results:
        return f"❌ No orders found with status: {status}\n\nValid statuses: Delivered, Shipped, Processing, Pending, Cancelled"
    
    output = f"📋 Found {len(results)} {status} order(s):\n\n"
    for order in results:
        output += f"• {order['order_id']} - {order['customer_name']} - ${order['total_amount']:.2f} - {order['order_date']}\n"
    
    return output

def search_order_by_tracking(tracking_number):
    """Search for book order by tracking number"""
    db = BookOrderDatabase()
    results = db.search_orders(tracking_number=tracking_number)
    
    if not results:
        return f"❌ No order found with tracking number: {tracking_number}\n\nPlease check the tracking number and try again."
    
    return db.format_order_for_display(results[0])

def search_orders_by_book(book_title):
    """Search for orders containing a specific book"""
    db = BookOrderDatabase()
    results = db.search_orders(book_title=book_title)
    
    if not results:
        return f"❌ No orders found containing book: {book_title}"
    
    output = f"📚 Found {len(results)} order(s) containing '{book_title}':\n\n"
    for order in results:
        output += f"• Order {order['order_id']} - {order['customer_name']} - Status: {order['status']}\n"
    
    return output
