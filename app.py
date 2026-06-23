import os

from cs50 import SQL
from flask import Flask, flash, redirect, render_template, request, session
from flask_session import Session
from werkzeug.security import check_password_hash, generate_password_hash

from helpers import apology, login_required, lookup, usd

# Configure application
app = Flask(__name__)

# Ensure templates are auto-reloaded
app.config["TEMPLATES_AUTO_RELOAD"] = True

# Custom filter
app.jinja_env.filters["usd"] = usd

# Configure session to use filesystem (instead of signed cookies)
app.config["SESSION_PERMANENT"] = False
app.config["SESSION_TYPE"] = "filesystem"
Session(app)

# Configure CS50 Library to use SQLite database
db = SQL("sqlite:///finance.db")


@app.after_request
def after_request(response):
    """Ensure responses aren't cached"""
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response.headers["Expires"] = 0
    response.headers["Pragma"] = "no-cache"
    return response


@app.route("/")
@login_required
def index():
    """Show portfolio of stocks"""
    # Get user's stock holdings
    stocks = db.execute(
        "SELECT symbol, SUM(shares) AS shares FROM holdings WHERE user_id = ? GROUP BY symbol", session["user_id"])
    # Get user's available cash
    rows = db.execute("SELECT cash FROM users WHERE id = ?", session["user_id"])
    cash = rows[0]["cash"]
    # Prepare stock summary list
    portfolio = []
    total_stock_value = 0
    for stock in stocks:
        symbol = stock["symbol"].upper()
        shares = stock["shares"]
        quote = lookup(symbol)
        if quote:
            price = quote["price"]
            total = shares * price
            total_stock_value += total
            portfolio.append({
                "symbol": symbol,
                "name": quote["name"],
                "shares": shares,
                "price": usd(price),
                "total": usd(total)
            })
    # Calculate grand total (cash + stock value)
    grand_total = total_stock_value + cash
    # Pass to template using usd() formatting
    return render_template("index.html", portfolio=portfolio, cash=usd(cash), total_stock_value=usd(total_stock_value), grand_total=usd(grand_total))


@app.route("/buy", methods=["GET", "POST"])
@login_required
def buy():
    """Buy shares of stock"""
    if request.method == "POST":
        if not request.form.get("symbol"):
            return apology("must provide stock symbol", 400)
        if not lookup(request.form.get("symbol")):
            return apology("stock not found", 400)
        if not request.form.get("shares").isdigit():
            return apology("shares must be a positive integer", 400)
        if not request.form.get("shares"):
            return apology("must provide number of shares", 400)
        if int(request.form.get("shares")) <= 0:
            return apology("must provide correct number of shares", 400)
        data = lookup(request.form.get("symbol"))
        total = data["price"] * int(request.form.get("shares"))
        rows = db.execute("SELECT cash FROM users WHERE id = ?", session["user_id"])
        cash = int(rows[0]["cash"])
        after_buying = cash - total
        if (after_buying) < 0:
            return apology("must provide correct number of shares", 400)
        db.execute("UPDATE users SET cash = ? WHERE id = ?", after_buying, session["user_id"])
        # db.execute("INSERT INTO holdings (user_id, symbol, shares) VALUES(?, ?, ?)",session["user_id"], 0, 0)
        db.execute("INSERT INTO holdings (user_id, symbol, shares) VALUES (?, ?, ?) ON CONFLICT(user_id, symbol) DO UPDATE SET shares = shares + ?",
                   session["user_id"], request.form.get("symbol").upper(), int(request.form.get("shares")), int(request.form.get("shares")))
        db.execute("INSERT INTO transactions (user_id, symbol, shares, price, type) VALUES(?, ?, ?, ?, ?)",
                   session["user_id"], request.form.get("symbol").upper(), int(request.form.get("shares")), data["price"], "BUY")
        # Redirect user to home page
        return redirect("/")
    return render_template("buy.html")


@app.route("/history")
@login_required
def history():
    """Show history of transactions"""
    # Get user's stock holdings
    adata = db.execute(
        "SELECT symbol,shares,price,type,timestamp FROM transactions WHERE user_id = ? ORDER BY timestamp DESC", session["user_id"])
    return render_template("history.html", adata=adata)


@app.route("/login", methods=["GET", "POST"])
def login():
    """Log user in"""

    # Forget any user_id
    session.clear()

    # User reached route via POST (as by submitting a form via POST)
    if request.method == "POST":
        # Ensure username was submitted
        if not request.form.get("username"):
            return apology("must provide username", 400)

        # Ensure password was submitted
        elif not request.form.get("password"):
            return apology("must provide password", 400)

        # Query database for username
        rows = db.execute(
            "SELECT * FROM users WHERE username = ?", request.form.get("username")
        )

        # Ensure username exists and password is correct
        if len(rows) != 1 or not check_password_hash(
            rows[0]["hash"], request.form.get("password")
        ):
            return apology("invalid username and/or password", 400)

        # Remember which user has logged in
        session["user_id"] = rows[0]["id"]

        # Redirect user to home page
        return redirect("/")

    # User reached route via GET (as by clicking a link or via redirect)
    else:
        return render_template("login.html")


@app.route("/logout")
def logout():
    """Log user out"""

    # Forget any user_id
    session.clear()

    # Redirect user to login form
    return redirect("/")


@app.route("/quote", methods=["GET", "POST"])
@login_required
def quote():
    """Get stock quote."""
    if request.method == "POST":
        if not request.form.get("symbol"):
            return apology("must provide symbol", 400)
        symbol = request.form.get("symbol").upper()
        data = lookup(symbol)
        if not data:
            return apology("invalid symbol", 400)
        return render_template("quoted.html", data=data)
    return render_template("quote.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    """Register user"""
    if request.method == "POST":
        # Ensure username was submitted
        try:
            if not request.form.get("username"):
                return apology("must provide username", 400)
        except ValueError:
            # Prevention of duplication of usernames
            return apology("duplicate username", 400)
        # Ensure password was submitted
        if not request.form.get("password"):
            return apology("must provide password", 400)
        if not request.form.get("password") == request.form.get("confirmation"):
            return apology("different password", 400)
        username = request.form.get("username")
        password = request.form.get("password")
        try:
            db.execute(
                "INSERT INTO users (username, hash) VALUES(?, ?)",
                username,
                generate_password_hash(password)
            )
        except ValueError:
            return apology("username already exists", 400)
        return redirect("/")
    return render_template("register.html")


@app.route("/sell", methods=["GET", "POST"])
@login_required
def sell():
    """Sell shares of stock"""
    if request.method == "POST":
        if not request.form.get("symbol"):
            return apology("must provide stock symbol", 400)
        if not request.form.get("shares"):
            return apology("must provide number of shares", 400)
        if not request.form.get("shares").isdigit():
            return apology("shares must be a positive integer", 400)
        if int(request.form.get("shares")) <= 0:
            return apology("must provide correct number of shares", 400)
        stock = db.execute("SELECT shares FROM holdings WHERE user_id = ? AND symbol = ?",
                           session["user_id"], request.form.get("symbol").upper())
        if not stock:
            return apology("you don't own that stock", 400)
        if int(request.form.get("shares")) > int(stock[0]["shares"]):
            return apology("insufficient shares", 400)

        data = lookup(request.form.get("symbol"))
        total = data["price"] * int(request.form.get("shares"))
        rows = db.execute("SELECT cash FROM users WHERE id = ?", session["user_id"])
        cash = int(rows[0]["cash"])
        after_buying = cash + total
        db.execute("UPDATE users SET cash = ? WHERE id = ?", after_buying, session["user_id"])
        db.execute("UPDATE holdings SET shares = shares - ? WHERE user_id = ? AND symbol = ?",
                   int(request.form.get("shares")), session["user_id"], request.form.get("symbol").upper())
        db.execute("INSERT INTO transactions (user_id, symbol, shares, price, type) VALUES(?, ?, ?, ?, ?)",
                   session["user_id"], request.form.get("symbol").upper(), int(request.form.get("shares")), data["price"], "SELL")
        db.execute("DELETE FROM holdings WHERE user_id = ? AND symbol = ? AND shares <= 0",
                   session["user_id"], request.form.get("symbol").upper())

        # Redirect user to home page
        return redirect("/")

    stocks = db.execute("SELECT symbol, shares FROM holdings WHERE user_id = ?", session["user_id"])
    # Prepare stock summary list
    portfolio = []
    total_stock_value = 0
    for stock in stocks:
        symbol = stock["symbol"].upper()
        portfolio.append({
            "symbol": symbol.upper(),
        })
    return render_template("sell.html", portfolio=portfolio)


@app.route("/addcash", methods=["GET", "POST"])
@login_required
def addcash():
    if request.method == "POST":
        if not request.form.get("addcash"):
            return apology("enter amount", 400)
        if not request.form.get("addcash").isdigit():
            return apology("amount must be a positive integer", 400)
        if int(request.form.get("addcash")) <= 0:
            return apology("amount must be a positive integer", 400)
        db.execute("UPDATE users SET cash = cash + ? WHERE id = ?",
                   request.form.get("addcash"), session["user_id"])
        db.execute("INSERT INTO transactions (user_id, symbol, shares, price, type) VALUES (?, NULL, NULL, ?, 'DEPOSIT')",
                   session["user_id"], request.form.get("addcash"))
        return redirect("/")
    return render_template("addcash.html")
