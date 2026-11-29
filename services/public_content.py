from datetime import date


ARTICLE_CATEGORIES = (
    "Getting started",
    "Planning",
    "Money basics",
    "Daily habits",
)

ARTICLES = (
    {
        "slug": "start-managing-personal-finances",
        "title": "How to Start Managing Your Personal Finances",
        "summary": (
            "Begin with a simple picture of what comes in, what goes out, "
            "and what you want your money to do."
        ),
        "published_on": date(2026, 11, 23),
        "category": "Getting started",
        "reading_minutes": 5,
        "sections": (
            {
                "heading": "Start with what you know",
                "paragraphs": (
                    "You do not need a complicated plan to begin. Write down "
                    "your regular income and the expenses you can already "
                    "identify, such as housing, utilities, transport, and food.",
                    "Use recent statements or receipts if they are available, "
                    "but do not wait for perfect records. A useful first view "
                    "is one you can update and understand.",
                ),
            },
            {
                "heading": "Track before you change",
                "paragraphs": (
                    "For a few weeks, record spending as it happens. Group "
                    "similar purchases into categories so patterns are easier "
                    "to see. The goal is to observe your habits, not to judge them.",
                ),
            },
            {
                "heading": "Choose one next step",
                "paragraphs": (
                    "After reviewing the picture, pick one manageable action: "
                    "set a monthly limit for a flexible category, plan for a "
                    "known bill, or review a recurring charge. Revisit the "
                    "plan regularly and adjust it when life changes.",
                ),
            },
        ),
    },
    {
        "slug": "common-money-management-mistakes",
        "title": "7 Common Money Management Mistakes",
        "summary": (
            "Small record-keeping habits can make a budget harder to use. "
            "Here are seven patterns to watch for."
        ),
        "published_on": date(2026, 11, 23),
        "category": "Daily habits",
        "reading_minutes": 5,
        "sections": (
            {
                "heading": "Mistakes that make the picture less useful",
                "paragraphs": (
                    "1. Forgetting small purchases. Frequent low-cost items "
                    "can add up, so record them alongside larger bills.",
                    "2. Mixing income and expenses. Keep the two separate so "
                    "you can tell whether a balance changed because of earnings "
                    "or spending.",
                    "3. Leaving transactions uncategorized. A consistent "
                    "category makes later comparisons possible.",
                    "4. Treating a budget as fixed. Update it when income, "
                    "priorities, or regular costs change.",
                ),
            },
            {
                "heading": "Mistakes that make plans harder to follow",
                "paragraphs": (
                    "5. Setting limits without looking at recent activity. "
                    "Start with observed spending and adjust gradually.",
                    "6. Ignoring irregular expenses. Include annual or seasonal "
                    "costs in the plan instead of being surprised by them.",
                    "7. Reviewing only after a problem. A brief regular check "
                    "helps you notice changes while there is still time to respond.",
                ),
            },
            {
                "heading": "Make the system easy to maintain",
                "paragraphs": (
                    "A simple routine is more useful than a detailed system "
                    "that is hard to keep up. Choose a regular review time, "
                    "correct obvious mistakes, and focus on one insight at a time.",
                ),
            },
        ),
    },
    {
        "slug": "income-vs-expenses",
        "title": "Income vs Expenses: Understanding the Difference",
        "summary": (
            "Learn how the two sides of a cash-flow picture relate, and why "
            "keeping them distinct improves decisions."
        ),
        "published_on": date(2026, 11, 23),
        "category": "Money basics",
        "reading_minutes": 4,
        "sections": (
            {
                "heading": "What counts as income?",
                "paragraphs": (
                    "Income is money received during a period, such as pay, "
                    "freelance earnings, or other deposits. Record the date and "
                    "source so it is easier to compare periods.",
                ),
            },
            {
                "heading": "What counts as an expense?",
                "paragraphs": (
                    "An expense is money paid out. Recurring bills and "
                    "occasional purchases both matter; categorizing them helps "
                    "explain where money went.",
                ),
            },
            {
                "heading": "Read the difference carefully",
                "paragraphs": (
                    "Subtracting expenses from income gives a period's net "
                    "cash flow. It is not the same as a complete picture of "
                    "wealth or debt, but it can show whether current spending "
                    "is supported by current income.",
                    "Compare like periods and check that all entries are "
                    "recorded before drawing conclusions.",
                ),
            },
        ),
    },
    {
        "slug": "create-monthly-budget",
        "title": "How to Create a Monthly Budget",
        "summary": (
            "Build a practical monthly plan from expected income, essential "
            "costs, flexible spending, and savings goals."
        ),
        "published_on": date(2026, 11, 23),
        "category": "Planning",
        "reading_minutes": 6,
        "sections": (
            {
                "heading": "Estimate income for the month",
                "paragraphs": (
                    "Start with the amount you reasonably expect to receive. "
                    "If income varies, use a cautious estimate and revisit the "
                    "plan when actual amounts are known.",
                ),
            },
            {
                "heading": "List commitments and priorities",
                "paragraphs": (
                    "Add essential bills and planned obligations first. Then "
                    "decide how much is available for flexible categories and "
                    "goals such as saving for a future expense.",
                ),
            },
            {
                "heading": "Make the plan adjustable",
                "paragraphs": (
                    "A budget is a guide, not a prediction. Check spending "
                    "during the month and move amounts only when doing so still "
                    "supports your priorities.",
                    "At month end, compare the plan with actual activity. "
                    "Use what you learn to make next month's estimates more realistic.",
                ),
            },
        ),
    },
    {
        "slug": "why-track-daily-expenses",
        "title": "Why Tracking Daily Expenses Matters",
        "summary": (
            "A short, consistent record can reveal patterns that are hard to "
            "notice from memory alone."
        ),
        "published_on": date(2026, 11, 23),
        "category": "Daily habits",
        "reading_minutes": 4,
        "sections": (
            {
                "heading": "Memory is not a ledger",
                "paragraphs": (
                    "People naturally remember large purchases more clearly "
                    "than routine ones. Recording transactions close to when "
                    "they happen reduces the chance of missing details.",
                ),
            },
            {
                "heading": "Patterns need consistent records",
                "paragraphs": (
                    "A few weeks of categorized entries can help distinguish "
                    "regular costs from one-off purchases. That context makes "
                    "budget limits and future plans more grounded.",
                ),
            },
            {
                "heading": "Keep the routine small",
                "paragraphs": (
                    "Choose a regular moment to enter and review transactions. "
                    "Correct dates or categories when needed, but avoid turning "
                    "tracking into a time-consuming project.",
                ),
            },
        ),
    },
)
