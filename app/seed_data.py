"""Sample tenants (all fictional) covering the four verticals. Edit freely or load your own."""

BUSINESSES = [
    {
        "slug": "ironcore-fitness",
        "name": "IronCore Fitness",
        "category": "gym",
        "whatsapp_number": "whatsapp:+14155238886",  # Twilio sandbox default; override with --number
        "currency": "INR",
        "greeting": "Hi! Welcome to IronCore Fitness 💪 I can help with plans, timings and booking a free trial.",
        "persona": (
            "IronCore Fitness is a gym in Madhapur, Hyderabad. Open Mon-Sat 5:30am-10:30pm, Sunday 7am-1pm. "
            "Facilities: strength zone, cardio deck, group classes (Zumba, HIIT, yoga), certified trainers, "
            "steam room. Free 1-day trial pass for new members."
        ),
        "required_lead_fields": ["name", "interest", "timeline"],
        "lead_hints": {
            "interest": "fitness goal and plan type (e.g. weight loss, muscle gain, general fitness)",
            "timeline": "when they would like to start or visit for the free trial",
        },
        "faqs": [
            ("What are your opening hours?", "We're open Mon-Sat 5:30am-10:30pm and Sunday 7am-1pm.", "timings hours open close"),
            ("Do you offer a free trial?", "Yes! New members get a free 1-day trial pass. Share your name and preferred day and we'll book it.", "trial free pass demo"),
            ("Where are you located?", "We're in Madhapur, Hyderabad, near the Hitech City metro station.", "location address map directions"),
            ("Do you have personal trainers?", "Yes, certified trainers are available. Personal training is an add-on, ask us for packages.", "trainer coach personal pt"),
            ("What is your cancellation and freeze policy?", "Memberships can be frozen for up to 30 days per year with 3 days notice. Fees are non-refundable after the first 7 days.", "cancel freeze refund pause policy"),
        ],
        "products": [
            ("Monthly Membership", "Full gym access, group classes included.", "membership", "monthly flexible", 2500),
            ("Quarterly Membership", "3 months, gym + group classes, 1 free diet consultation.", "membership", "quarterly value", 6500),
            ("Annual Membership", "12 months, best value, includes 2 PT sessions and steam room.", "membership", "annual yearly best value", 18000),
            ("Personal Training (12 sessions)", "One-on-one coaching for weight loss or muscle gain.", "training", "personal trainer weight loss muscle gain", 9000),
            ("Student Plan", "Quarterly membership at student rate, valid college ID needed.", "membership", "student discount", 4800),
        ],
    },
    {
        "slug": "skyline-realty",
        "name": "Skyline Realty",
        "category": "real_estate",
        "whatsapp_number": "whatsapp:+14155550102",
        "currency": "INR",
        "greeting": "Hello! Welcome to Skyline Realty 🏡 Looking to buy or rent in Hyderabad? I can share options and book a site visit.",
        "persona": (
            "Skyline Realty helps buyers and renters in Hyderabad (Gachibowli, Kondapur, Kokapet, Miyapur). "
            "Site visits Mon-Sat 10am-6pm. Brokerage is 1% for buyers; no brokerage on direct-from-builder launches. "
            "All listings are RERA registered."
        ),
        "required_lead_fields": ["name", "interest", "budget", "location"],
        "lead_hints": {
            "interest": "buy or rent, and property type (e.g. 2BHK apartment, villa, plot)",
            "location": "preferred area in Hyderabad",
            "budget": "budget range",
        },
        "faqs": [
            ("Do you charge brokerage?", "Buyers pay 1% brokerage. There is no brokerage on direct-from-builder launches.", "brokerage commission fee"),
            ("Are your properties RERA registered?", "Yes, every listing we share is RERA registered.", "rera legal approved"),
            ("Can I schedule a site visit?", "Of course! Site visits run Mon-Sat 10am-6pm. Tell me the property and a day that suits you.", "visit tour see schedule"),
            ("Do you help with home loans?", "Yes, we have tie-ups with major banks and can help with loan pre-approval.", "loan finance emi bank"),
        ],
        "products": [
            ("2BHK Apartment, Kondapur", "1,150 sq ft, gated community, 2 parking slots, ready to move.", "buy apartment", "2bhk kondapur ready", 8500000),
            ("3BHK Apartment, Gachibowli", "1,650 sq ft, clubhouse and pool, near the IT corridor.", "buy apartment", "3bhk gachibowli luxury", 14500000),
            ("Villa, Kokapet", "4BHK gated villa, 3,200 sq ft, private garden, RERA approved.", "buy villa", "4bhk villa kokapet garden", 38000000),
            ("2BHK for Rent, Miyapur", "Semi-furnished, 1,000 sq ft, 5 min from the metro.", "rent apartment", "2bhk miyapur semi furnished", 22000),
            ("3BHK for Rent, Gachibowli", "Fully furnished, 1,700 sq ft, gated community.", "rent apartment", "3bhk gachibowli furnished", 48000),
        ],
    },
    {
        "slug": "globalpath-overseas",
        "name": "GlobalPath Overseas Education",
        "category": "study_abroad",
        "whatsapp_number": "whatsapp:+14155550103",
        "currency": "INR",
        "greeting": "Hi! Welcome to GlobalPath 🌍 I can help you shortlist countries, courses and next steps for studying abroad.",
        "persona": (
            "GlobalPath is a study-abroad consultancy for Canada, UK, USA, Australia and Germany. "
            "Services: profile evaluation, university shortlisting, SOP/LOR review, application filing, visa guidance, "
            "IELTS/PTE coaching. Free first counselling session (30 min) online or at the Ameerpet office."
        ),
        "required_lead_fields": ["name", "interest", "timeline", "email"],
        "lead_hints": {
            "interest": "target country and course (e.g. MS Computer Science in Canada)",
            "timeline": "target intake (e.g. Fall 2027)",
            "notes": "latest qualification, percentage/CGPA, IELTS/GRE status",
        },
        "faqs": [
            ("Is the first counselling session free?", "Yes, the first 30-minute counselling session is free, online or at our Ameerpet office.", "free counselling session consultation"),
            ("Which countries do you cover?", "We cover Canada, the UK, the USA, Australia and Germany.", "countries destinations"),
            ("Do you help with visa applications?", "Yes, we guide you through documents, financial proof and visa interview preparation.", "visa documents interview"),
            ("Do you offer IELTS coaching?", "Yes, we run IELTS and PTE coaching batches, weekday and weekend.", "ielts pte coaching exam english"),
            ("Do you help with scholarships?", "We help identify university scholarships and funding options that match your profile.", "scholarship funding aid loan"),
        ],
        "products": [
            ("Profile Evaluation & Shortlisting", "Detailed profile review and a shortlist of 8-10 universities.", "service", "shortlist evaluation profile", 5000),
            ("Complete Application Package (per country)", "Shortlisting, SOP/LOR support, application filing and offer follow-up.", "service", "application sop lor admission", 35000),
            ("Visa Guidance Package", "Document checklist, financial proof review and mock interview.", "service", "visa interview documents", 15000),
            ("IELTS Coaching (6 weeks)", "Live classes, mock tests and speaking practice.", "coaching", "ielts english exam", 12000),
            ("PTE Coaching (4 weeks)", "Focused PTE Academic preparation with mock tests.", "coaching", "pte english exam", 10000),
        ],
    },
    {
        "slug": "urban-threads",
        "name": "Urban Threads",
        "category": "retail",
        "whatsapp_number": "whatsapp:+14155550104",
        "currency": "INR",
        "greeting": "Hey! Welcome to Urban Threads 👕 Ask me about styles, sizes, delivery or order help.",
        "persona": (
            "Urban Threads is an online and in-store clothing brand (Jubilee Hills, Hyderabad). "
            "Free delivery above INR 999, standard delivery 3-5 days across India. 15-day easy returns on unworn items "
            "with tags. COD available. Store open daily 11am-9pm."
        ),
        "required_lead_fields": ["name", "interest"],
        "lead_hints": {
            "interest": "what they want to buy (item, size, colour)",
            "notes": "size, colour and any occasion",
        },
        "faqs": [
            ("What is your return policy?", "We offer 15-day returns on unworn items with tags. Refunds go to the original payment method within 5-7 days.", "return refund exchange"),
            ("How long does delivery take?", "Standard delivery takes 3-5 days across India. Delivery is free above INR 999.", "delivery shipping time days free"),
            ("Do you have cash on delivery?", "Yes, cash on delivery is available on orders up to INR 5,000.", "cod cash payment"),
            ("Where is your store?", "Our store is in Jubilee Hills, Hyderabad, open daily 11am-9pm.", "store location address timings"),
        ],
        "products": [
            ("Classic Oxford Shirt", "Cotton oxford shirt, regular fit, sizes S-XXL, white/blue/sage.", "shirts", "shirt formal cotton office", 1499),
            ("Everyday Graphic Tee", "Soft 100% cotton tee, relaxed fit, assorted prints.", "tshirts", "tshirt tee casual graphic", 699),
            ("Slim Fit Chinos", "Stretch cotton chinos, sizes 28-38, khaki/navy/olive.", "trousers", "chinos pants trousers slim", 1799),
            ("Denim Jacket", "Mid-wash denim jacket, unisex, sizes S-XL.", "jackets", "denim jacket winter layering", 2999),
            ("Linen Summer Shirt", "Breathable linen shirt, relaxed fit, great for summer.", "shirts", "linen summer shirt beach", 1899),
        ],
    },
]
