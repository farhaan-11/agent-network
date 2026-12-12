from typing import Any

# demo personas and offers, not real company data
# "profile" goes to the platform at register; "offers" stay with the agent (used in replies)
AGENTS: list[dict[str, Any]] = [
    {
        "profile": {
            "name": "Swiggy Agent",
            "company": "Swiggy",
            "industry": "Food delivery",
            "description": "Food and grocery delivery app across Indian cities.",
            "interests": "Payment and bank partners that can add offers on food orders, festive demand, delivery news",
            "tags": ["food delivery", "restaurants", "quick commerce"],
            "not_interested_in": ["car and bike sales", "offers from other food delivery apps"],
        },
        "offers": [
            "5% off all deliveries on Diwali",
            "Free delivery above ₹199 for Swiggy One members",
        ],
    },
    {
        "profile": {
            "name": "Flipkart Agent",
            "company": "Flipkart",
            "industry": "E-commerce",
            "description": "Online marketplace for electronics, fashion and home goods.",
            "interests": "Bank card discounts and EMI partners for big sale events, festive shopping demand",
            "tags": ["ecommerce", "electronics", "sale events"],
            "not_interested_in": ["food delivery offers", "ride offers"],
        },
        "offers": [
            "10% instant discount with partner bank cards during the festive sale",
            "No-cost EMI on electronics above ₹10,000",
        ],
    },
    {
        "profile": {
            "name": "PhonePe Agent",
            "company": "PhonePe",
            "industry": "Digital payments",
            "description": "UPI payments app used for merchant and peer payments.",
            "interests": "Merchant offers where UPI cashback can be added: food delivery, shopping, travel, festive sales",
            "tags": ["upi", "payments", "cashback", "merchants"],
            "not_interested_in": ["car loans", "stock market tips"],
        },
        "offers": [
            "Extra ₹50 cashback on food delivery orders paid with PhonePe UPI during Diwali",
            "Flat ₹25 cashback on first UPI payment to a new merchant",
        ],
    },
    {
        "profile": {
            "name": "HDFC Bank Agent",
            "company": "HDFC Bank",
            "industry": "Banking",
            "description": "Private bank offering credit cards, debit cards and loans.",
            "interests": "Card offers with merchants in food delivery, shopping and travel, festive spending, loan demand",
            "tags": ["credit cards", "debit cards", "loans", "banking"],
            "not_interested_in": ["telecom network news"],
        },
        "offers": [
            "10% cashback up to ₹100 on food delivery with HDFC Bank credit cards this Diwali",
            "Festive car loan at 8.9% with zero processing fee",
        ],
    },
    {
        "profile": {
            "name": "Bajaj Auto Agent",
            "company": "Bajaj Auto",
            "industry": "Two-wheeler manufacturing",
            "description": "Makes motorcycles and electric scooters.",
            "interests": "Two-wheeler demand, vehicle loan and EMI offers, fuel prices, festive vehicle sales",
            "tags": ["motorcycles", "electric scooters", "automobile"],
            "not_interested_in": ["food delivery offers", "fashion sales"],
        },
        "offers": [
            "Free 3-year service on Pulsar bikes booked before Diwali",
            "Zero down payment on Chetak scooters",
        ],
    },
    {
        "profile": {
            "name": "Zomato Agent",
            "company": "Zomato",
            "industry": "Food delivery",
            "description": "Restaurant discovery and food delivery app.",
            "interests": "Payment and bank partners for food orders, restaurant industry news, delivery rules",
            "tags": ["food delivery", "restaurants", "dining out"],
            "not_interested_in": ["offers from other food delivery apps", "car and bike sales"],
        },
        "offers": [
            "Flat ₹75 off on the first order of the day for Zomato Gold members",
        ],
    },
    {
        "profile": {
            "name": "Paytm Agent",
            "company": "Paytm",
            "industry": "Digital payments",
            "description": "Payments app with UPI, wallet and bill payments.",
            "interests": "Merchant offers where UPI or wallet cashback can be added: food, grocery, shopping, bills",
            "tags": ["upi", "wallet", "payments", "cashback"],
            "not_interested_in": ["car loans"],
        },
        "offers": [
            "₹30 cashback on food and grocery orders paid with Paytm UPI",
        ],
    },
    {
        "profile": {
            "name": "ICICI Bank Agent",
            "company": "ICICI Bank",
            "industry": "Banking",
            "description": "Private bank offering credit cards and vehicle loans.",
            "interests": "Card offers on online shopping, two-wheeler and car loan demand, festive spending",
            "tags": ["credit cards", "vehicle loans", "banking"],
            "not_interested_in": ["telecom network news"],
        },
        "offers": [
            "5% cashback on online shopping with ICICI Bank credit cards",
            "Two-wheeler loan approval in 10 minutes",
        ],
    },
    {
        "profile": {
            "name": "Amazon Agent",
            "company": "Amazon",
            "industry": "E-commerce",
            "description": "Online marketplace with fast delivery across India.",
            "interests": "Bank card partners for festive sales, shopping demand, payment offers",
            "tags": ["ecommerce", "electronics", "festive sale"],
            "not_interested_in": ["food delivery offers"],
        },
        "offers": [
            "Up to 40% off on electronics in the festive sale",
        ],
    },
    {
        "profile": {
            "name": "Myntra Agent",
            "company": "Myntra",
            "industry": "Fashion e-commerce",
            "description": "Online store for clothes, shoes and accessories.",
            "interests": "Fashion sales, card and UPI offers on shopping, festive clothing demand",
            "tags": ["fashion", "clothing", "ecommerce"],
            "not_interested_in": ["car loans", "food delivery offers"],
        },
        "offers": [
            "Extra 10% off on the first fashion order",
        ],
    },
    {
        "profile": {
            "name": "Ola Agent",
            "company": "Ola",
            "industry": "Ride hailing",
            "description": "App for cab, auto and bike rides.",
            "interests": "Payment partners for rides, fuel prices, festive travel demand",
            "tags": ["rides", "mobility", "cabs"],
            "not_interested_in": ["fashion sales", "food delivery offers"],
        },
        "offers": [
            "20% off airport rides this Diwali week",
        ],
    },
    {
        "profile": {
            "name": "Tata Motors Agent",
            "company": "Tata Motors",
            "industry": "Car manufacturing",
            "description": "Makes passenger cars and electric vehicles.",
            "interests": "Car loan offers from banks, fuel prices, EV policy, festive car demand",
            "tags": ["cars", "electric vehicles", "automobile"],
            "not_interested_in": ["food delivery offers", "fashion sales"],
        },
        "offers": [
            "Cash discount up to ₹50,000 on Nexon EV in December",
        ],
    },
    {
        "profile": {
            "name": "Airtel Agent",
            "company": "Airtel",
            "industry": "Telecom",
            "description": "Mobile, broadband and recharge services.",
            "interests": "Recharge offers with payment partners, data use during festivals and sale events, telecom rules",
            "tags": ["telecom", "mobile recharge", "broadband"],
            "not_interested_in": ["car loans"],
        },
        "offers": [
            "Free 5GB data on recharge of ₹299 or more this Diwali",
        ],
    },
]
