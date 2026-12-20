"""Deterministic evaluation PDF built strictly from the MU B.Sc. (IT) Sem III & IV syllabus facts."""

from __future__ import annotations

SYLLABUS_FILENAME = "mu_bsc_it_sem3_4_syllabus.pdf"

# Page indices match the 1-based page numbers in the University of Mumbai PDF shared for testing.
# Pages with sparse divider text (<50 chars) are preserved so ingestion mirrors real structure.
SYLLABUS_PAGES: list[str] = [
    # Page 1
    (
        "AC - 28/03/2025 Item No. - 6.9 (N) As Per NEP 2020\n"
        "University of Mumbai\n"
        "Syllabus for Major Vertical - 1 & 4\n"
        "Name of the Programme - B.Sc. (Information Technology)\n"
        "Faculty of Science and Technology\n"
        "Board of Studies in Information Technology\n"
        "U.G. Second Year Programme Exit Degree: U.G. Diploma in Information Technology\n"
        "Semester III & IV\n"
        "From the Academic Year 2025-26"
    ),
    # Page 2
    (
        "University of Mumbai (As per NEP 2020)\n"
        "Title of program: B.Sc. (Information Technology)\n"
        "Exit Degree: U.G. Diploma in Information Technology\n"
        "Scheme of Examination: NEP 40% Internal, 60% External Semester End Examination. "
        "Individual Passing in Internal and External Examination.\n"
        "Standards of Passing: 40%\n"
        "Credit Structure: R. SU-510C, R. SU-510D\n"
        "Semesters: Sem. III & IV\n"
        "Program Academic Level: 5.00\n"
        "Pattern: Semester. Status: New.\n"
        "To be implemented from Academic Year: 2025-26"
    ),
    # Page 3
    (
        "Under Graduate Diploma in Information Technology - Credit Structure (Sem. III & IV)\n"
        "R. SU-510C Semester III: Major 8 (Python Programming, Data Structures, Operating System, Major Practical 3), "
        "Minor 4, OE 2, VSC 2 (Applied Mathematics), AEC 2, FP 2, CC 2. Total Sem III Credits: 22.\n"
        "R. SU-510D Semester IV: Major 8 (Core Java, Software Engineering, Computer Networks, Major Practical 4), "
        "Minor 4, OE 2, SEC 2 (Computer Graphics OR Mobile Programming), AEC 2, CEP 2, CC 2. Total Sem IV Credits: 22.\n"
        "Exit option: Award of UG Diploma in Major and Minor with 88 cumulative credits and an additional 4 credits core NSQF course or Internship."
    ),
    # Page 4 (sparse divider)
    "Sem. - III",
    # Page 5 (sparse divider)
    "Vertical - 1 Major",
    # Page 6
    (
        "Syllabus B.Sc. (Information Technology) Sem. III\n"
        "Title of Paper: Python Programming\n"
        "Vertical: Major. Type: Theory.\n"
        "Credits: 2 credits (1 credit = 15 Hours for Theory in a semester, Total 30 hours).\n"
        "Hours Allotted: 30 Hours. Marks Allotted: 50.\n"
        "Course focuses on syntax, data structures, control flow, arrays, NumPy, functions, lambda, files, regex, and datetime."
    ),
    # Page 7
    (
        "Python Programming Module 1 (15 Hrs): Basic Elements of Python Programming, Data types, Dictionary, Sets, "
        "Control Statements (if, else, while, for, break, continue, pass, assert, return), "
        "Arrays and NumPy indexing/slicing, Functions, Recursive Functions, Anonymous or Lambda Functions, Modules, Strings."
    ),
    # Page 8
    (
        "Python Programming Module 2 (15 Hrs): Lists, Tuples, Dictionaries, Files in Python (text, binary, with statement, pickle, seek, tell), "
        "Regular Expressions, Date And Time, Calendar Module.\n"
        "Internal Continuous Assessment: 40% (Class test 1 of 15 marks, Class test 2 of 15 marks, average 15 marks + Quizzes 5 marks = Total 20 marks).\n"
        "Semester End Examination: 60% (30 Marks, 1 hr duration)."
    ),
    # Page 9
    (
        "Title of Paper: DATA STRUCTURES\n"
        "Vertical: Major. Type: Theory.\n"
        "Credits: 2 credits (Total 30 hours). Hours Allotted: 30 Hours. Marks Allotted: 50 Marks.\n"
        "Module 1 (15 Hrs): Introduction, ADT, linear and non-linear, Big O notation, Arrays and Linked Lists, "
        "Stacks and Queues (infix to postfix), Recursion (factorial, Fibonacci)."
    ),
    # Page 10
    (
        "DATA STRUCTURES Module 2 (15 Hrs): Trees (binary trees, inorder, preorder, postorder, BST), "
        "Hashing (separate chaining), Sorting and Searching (bubble sort, insertion sort, selection sort, linear search, binary search).\n"
        "References: Karumanchi, Cormen (CLRS 4th Edition MIT Press 2022)."
    ),
    # Page 11 (preserves real PDF table value: Marks Allotted: 30)
    (
        "Title of Paper: Operating System\n"
        "Vertical: Major. Type: Theory.\n"
        "Credits: 2 credits (Total 30 hours). Hours Allotted: 30. Marks Allotted: 30.\n"
        "Module 1 (15 Hrs): Process Management, Scheduling Algorithms, Threads, Process Synchronization, Peterson's Solution, Semaphores.\n"
        "Module 2 (15 Hrs): Memory Management (Paging, Segmentation, Virtual Memory, Demand Paging, Thrashing), Deadlock, File System Interface."
    ),
    # Page 12
    (
        "Operating System Books and Reference: William Stallings, Abraham Silberschatz, Godbole and Kahate.\n"
        "Internal Continuous Assessment: 40% (20 marks). Semester End Examination: 60% (30 Marks, 1 hr duration)."
    ),
    # Page 13
    (
        "Title of Paper: Major Practical 3\n"
        "Vertical: Major. Type: Practical. Credits: 2 credits (30 Hours of Practical work). Marks Allotted: 50 Marks.\n"
        "Covers Python advanced scripting, regular expressions, file handling, date/time, NumPy, and Data Structures implementations."
    ),
    # Page 14
    (
        "Major Practical 3 Module 1 (30 Hrs): Python programs for SGPI grade calculation (9.00-10.00 O, 8.00-8.99 A+, below 4 F), "
        "Fibonacci series, sum of digits, NumPy arrays, Armstrong, Palindrome, recursive factorial, lambda functions."
    ),
    # Page 15
    (
        "Major Practical 3 Module 1 continued: geometry.py module, regular expressions on HTML files, comparing dates in DD/MM/YYYY format.\n"
        "Module 2 (30 Hrs): Array operations, singly linked list, stack infix to postfix, queue, BST, tree traversals."
    ),
    # Page 16
    (
        "Major Practical 3 Evaluation: Internal 40% (2.5 marks per practical writeup totaling 50 converted to 20 marks). "
        "External practical exam: 30 marks, Duration 2 hours. Certified copy of Journal is compulsory to appear for the practical examination. "
        "Practical Slip: Q1 Module 1 (13 marks), Q2 Module 2 (12 marks), Q3 Journal and Viva (05 marks)."
    ),
    # Page 17 (sparse divider)
    "Sem. - IV",
    # Page 18 (sparse divider)
    "Vertical - 1 Major",
    # Page 19
    (
        "Title of Paper: Core Java\n"
        "Vertical: Major. Type: Theory. Credits: 2 credits (30 hours). Marks Allotted: 50.\n"
        "Module 1 (15 Hrs): Introduction to Java, OOP concepts, Decision Making and Loops, Classes and Objects, "
        "StringBuffer and StringBuilder, Constructors, this and super keywords, Access Modifiers, static, garbage collection."
    ),
    # Page 20
    (
        "Core Java Module 2 (15 Hrs): Interfaces, Abstract Classes, Multiple Interface Implementation, Packages, "
        "Exception handling (try, catch, finally, throw, throws), Introduction to Threads and Thread Lifecycle.\n"
        "Reference: Java The Complete Reference by Herbert Schildt 12th Edition 2022."
    ),
    # Page 21
    (
        "Title of Paper: Software Engineering\n"
        "Vertical: Major. Type: Theory. Credits: 2 credits (30 hours). Marks Allotted: 50.\n"
        "Course provides an in-depth understanding of Scrum, an Agile framework: Scrum Master, Product Owner, Development Team, "
        "Sprint, Product Backlog, Sprint Backlog, Increment, Sprint Review, Sprint Retrospectives, Waterfall model, Risk and Cost Management."
    ),
    # Page 22
    (
        "Software Engineering Books and References: Agile Scrum by Rama Bedarkar (Wiley 2020), Mastering Professional Scrum, "
        "Software in 30 Days by Ken Schwaber and Jeff Sutherland. External Exam: 30 Marks, 1 hour duration."
    ),
    # Page 23
    (
        "Title of Paper: Computer Networks\n"
        "Vertical: Major. Type: Theory. Credits: 2 credits (30 hours). Marks Allotted: 50.\n"
        "Module 1 (15 Hrs): OSI Model, TCP/IP Protocol Suite, IPv4 and IPv6 Addressing, ARP, ICMPv4, Mobile IP, Unicast Routing (RIP, OSPF, BGP).\n"
        "Module 2 (15 Hrs): UDP, TCP, DHCP, DNS, TELNET, SSH, FTP, TFTP, HTTP, SMTP, POP, IMAP, MIME."
    ),
    # Page 24
    "Computer Networks Format of Question Paper: Semester End Examination 30 Marks, Duration 1 hour. Q1 from Module 1 (15 marks), Q2 from Module 2 (15 marks).",
    # Page 25
    (
        "Title of Paper: Major Practical 4\n"
        "Vertical: Major. Type: Practical. Credits: 2 credits (30 Hours). Marks Allotted: 50 Marks.\n"
        "Hands-on Java programming practicals and Computer Networking practicals (LAN setup, IP subnetting, routing protocols)."
    ),
    # Page 26
    "Major Practical 4 Module 1 (30 Hrs): Java programs for loops, matrix multiplication, single/multilevel/hierarchical inheritance, abstract class, method overloading and overriding, interfaces.",
    # Page 27
    "Major Practical 4 Module 2 (30 Hrs): LAN setup, ping, traceroute, netstat, arp, ipconfig, nslookup, IPv4 subnetting, static/RIP/OSPF/BGP routing, DHCP, DNS, HTTP, Telnet, FTP, Wireshark packet analyzer.",
    # Page 28
    "Major Practical 4 Books: Schildt, Horstmann, Cisco CCNA 200-301 Official Cert Guide. Practical exam 30 marks, 2 hours, certified journal compulsory.",
    # Page 29 (sparse divider)
    "Vertical - 4",
    # Page 30 (sparse divider)
    "VSC",
    # Page 31
    (
        "Syllabus B.Sc. (Information Technology) Sem. III\n"
        "Title of Paper: APPLIED MATHEMATICS\n"
        "Vertical: Vocational Skill Course (VSC). Type: Theory. Credits: 2 credits (30 Hours). Marks Allotted: 50 Marks.\n"
        "Module 1 (15 Hrs): Complex Numbers (Argand's Diagram, Polar form, hyperbolic functions) and Laplace Transform."
    ),
    # Page 32
    (
        "APPLIED MATHEMATICS Module 1.3: Inverse Laplace Transform, Heaviside Unit Step Function, Dirac-delta Function.\n"
        "Module 2 (15 Hrs): First-order and higher-degree differential equations, Clairaut's form, Linear Differential Equations with Constant Coefficients.\n"
        "References: P. N. Wartikar and J. N. Wartikar, B. S. Grewal."
    ),
    # Page 33 (sparse divider)
    "SEC",
    # Page 34
    (
        "Syllabus B.Sc. (Information Technology) Sem. IV\n"
        "Title of Paper: Computer Graphics\n"
        "Vertical: Skill Enhancement Course (SEC). Type: Practical. Credits: 2 credits (30 Hours). Marks Allotted: 50 Marks.\n"
        "2D transformations (translation, rotation, scaling, shearing, reflection), animations using Python (Matplotlib, Pygame, OpenCV) or C/C++."
    ),
    # Page 35
    "Computer Graphics Module 1 (30 Hrs): DDA line drawing algorithm, Bresenham's line algorithm, Midpoint Circle algorithm, boundary-fill, flood-fill, Cohen-Sutherland line clipping.",
    # Page 36
    "Computer Graphics Module 2 (30 Hrs): Bouncing ball animation, RGB and HSI color models, Bezier curves, 2D game basics, parallax scrolling, path animation.",
    # Page 37
    "Computer Graphics Evaluation: Practical exam 30 marks, 2 hours duration, certified journal compulsory. Books: Bernard Korites (Apress 2023), Gabriel Gambetta (2021).",
    # Page 38
    (
        "Syllabus B.Sc. (Information Technology) Sem. IV\n"
        "Title of Paper: Mobile Programming\n"
        "Vertical: Skill Enhancement Course (SEC). Type: Practical. Credits: 2 credits (30 Hours). Marks Allotted: 50 Marks.\n"
        "Fundamentals of Flutter and Dart for cross-platform mobile apps for Android and iOS. StatelessWidget, StatefulWidget, MediaQuery, forms, navigation, animations, http package, FutureBuilder."
    ),
    # Page 39
    "Mobile Programming Module 1 (30 Hrs): Install Flutter SDK, flutter doctor, Dart control flow, MaterialApp, Text, Column, Row, Scaffold, FloatingActionButton, counter app, TextField, Stack.",
    # Page 40
    "Mobile Programming Module 2 (30 Hrs): MediaQuery responsive UI, TextFormField validation, Navigator, Drawer, ListView, GridView, GestureDetector, AnimatedContainer, FadeTransition, Slider, Switch light/dark theme, http API, FutureBuilder.",
    # Page 41
    "Mobile Programming Practical Slip: Q2 From Module 2 (12 marks), Q3 Journal and Viva (05 marks).",
    # Page 42
    (
        "QUESTION PAPER PATTERN (External and Internal)\n"
        "Theory Internal Continuous Assessment: 40% (20 marks: average of two 15-mark class tests = 15 marks + quizzes/assignments 5 marks). "
        "Theory Semester End Examination: 60% (30 Marks, 1 hr duration). Q1 from Module 1 (15 marks), Q2 from Module 2 (15 marks).\n"
        "Practical Examination: Internal 40% (20 marks), External 60% (30 marks, 2 hours duration). Certified copy of Journal is compulsory. "
        "Practical Slip: Q1 Module 1 (13 marks), Q2 Module 2 (12 marks), Q3 Journal and Viva (05 marks)."
    ),
    # Page 43
    (
        "Letter Grades and Grade Points:\n"
        "9.00 - 10.00 | 90.0 - 100% | O (Outstanding) | Grade Point 10\n"
        "8.00 - < 9.00 | 80.0 - < 90.0% | A+ (Excellent) | Grade Point 9\n"
        "7.00 - < 8.00 | 70.0 - < 80.0% | A (Very Good) | Grade Point 8\n"
        "6.00 - < 7.00 | 60.0 - < 70.0% | B+ (Good) | Grade Point 7\n"
        "5.50 - < 6.00 | 55.0 - < 60.0% | B (Above Average) | Grade Point 6\n"
        "5.00 - < 5.50 | 50.0 - < 55.0% | C (Average) | Grade Point 5\n"
        "4.00 - < 5.00 | 40.0 - < 50.0% | P (Pass) | Grade Point 4\n"
        "Below 4.00 | Below 40.0% | F (Fail) | Grade Point 0\n"
        "Ab (Absent) | - | Ab (Absent) | Grade Point 0"
    ),
]
