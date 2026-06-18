"""Run once to insert the 30 new CS books into university_library."""
import mysql.connector, sys

PASSWORD = ""
if "--password" in sys.argv:
    PASSWORD = sys.argv[sys.argv.index("--password") + 1]

BOOKS = [
    # Machine Learning & Deep Learning
    ('978-1491962299','Hands-On Machine Learning','Aurelien Geron','Machine Learning','C3-05','SSUET-LIB-CS-011',2),
    ('978-0262035613','Deep Learning','Goodfellow et al.','Machine Learning','C3-06','SSUET-LIB-CS-012',2),
    ('978-1617294433','Deep Learning with Python','Francois Chollet','Machine Learning','C3-07','SSUET-LIB-CS-013',2),
    ('978-1492032649','Machine Learning with Scikit-Learn','Aurelien Geron','Machine Learning','C3-08','SSUET-LIB-CS-014',1),
    # Cybersecurity
    ('978-1492077862','The Web Application Hackers Handbook','Stuttard & Pinto','Cybersecurity','F1-01','SSUET-LIB-CS-015',1),
    ('978-0134685991','Computer Security: Art and Science','Matt Bishop','Cybersecurity','F1-02','SSUET-LIB-CS-016',1),
    ('978-1492056553','Practical Malware Analysis','Sikorski & Honig','Cybersecurity','F1-03','SSUET-LIB-CS-017',3),
    ('978-1119560326','Ethical Hacking and Penetration Testing','Rafay Baloch','Cybersecurity','F1-04','SSUET-LIB-CS-018',2),
    # Cloud Computing & DevOps
    ('978-1492077053','Cloud Native Patterns','Cornelia Davis','Cloud Computing','G2-01','SSUET-LIB-CS-019',1),
    ('978-1491975459','Kubernetes in Action','Marko Luksa','Cloud Computing','G2-02','SSUET-LIB-CS-020',2),
    ('978-1492083504','Docker: Up & Running','Sean Kane & Karl Matthias','DevOps','G2-03','SSUET-LIB-CS-021',1),
    ('978-0321601919','Continuous Delivery','Jez Humble & David Farley','DevOps','G2-04','SSUET-LIB-CS-022',3),
    # Web & Mobile Development
    ('978-1491927007','Learning React','Alex Banks & Eve Porcello','Web Development','A2-10','SSUET-LIB-CS-023',2),
    ('978-1492052203','Flutter in Action','Eric Windmill','Mobile Development','A2-11','SSUET-LIB-CS-024',2),
    ('978-1617294631','Android Programming: Big Nerd Ranch','Phillips & Stewart','Mobile Development','A2-12','SSUET-LIB-CS-025',1),
    ('978-0135264027','Node.js Design Patterns','Mario Casciaro','Web Development','A2-13','SSUET-LIB-CS-026',1),
    # Data Structures & Algorithms
    ('978-0672324536','Data Structures & Algorithms in Java','Robert Lafore','Data Structures','B2-10','SSUET-LIB-CS-027',1),
    ('978-0984782857','Cracking the Coding Interview','Gayle Laakmann McDowell','Algorithms','B2-11','SSUET-LIB-CS-028',2),
    ('978-0486428987','Graph Theory','Frank Harary','Algorithms','B2-12','SSUET-LIB-CS-029',1),
    # Operating Systems
    ('978-0133594681','Operating System Concepts','Silberschatz et al.','Operating Systems','H1-01','SSUET-LIB-CS-030',1),
    ('978-0131429383','Modern Operating Systems','Andrew Tanenbaum','Operating Systems','H1-02','SSUET-LIB-CS-031',2),
    ('978-0131411548','The Linux Programming Interface','Michael Kerrisk','Operating Systems','H1-03','SSUET-LIB-CS-032',3),
    # Compiler Design & Theory of Computation
    ('978-0321486813','Compilers: Principles Techniques & Tools','Aho et al.','Compiler Design','H2-01','SSUET-LIB-CS-033',1),
    ('978-0262162708','Introduction to the Theory of Computation','Michael Sipser','Theory of Computation','H2-02','SSUET-LIB-CS-034',2),
    # Software Testing & QA
    ('978-0321534460','The Art of Software Testing','Myers et al.','Software Testing','A1-25','SSUET-LIB-CS-035',1),
    ('978-1491950364','Agile Testing','Lisa Crispin','Software Testing','A1-26','SSUET-LIB-CS-036',2),
    # Computer Vision & NLP
    ('978-1491978238','Programming Computer Vision with Python','Jan Erik Solem','Computer Vision','C4-01','SSUET-LIB-CS-037',2),
    ('978-1491954348','Natural Language Processing with Python','Bird Klein & Loper','NLP','C4-02','SSUET-LIB-CS-038',2),
    # Blockchain & Distributed Systems
    ('978-1491920497','Mastering Bitcoin','Andreas Antonopoulos','Blockchain','I1-01','SSUET-LIB-CS-039',1),
    ('978-1492054238','Designing Distributed Systems','Brendan Burns','Distributed Systems','I1-02','SSUET-LIB-CS-040',3),
]

try:
    cn  = mysql.connector.connect(host='127.0.0.1', port=3306,
                                  user='root', password=PASSWORD,
                                  database='university_library')
    cur = cn.cursor()
    sql = ('INSERT IGNORE INTO books '
           '(isbn, title, author, category, shelf_location, qr_code, branch_id) '
           'VALUES (%s,%s,%s,%s,%s,%s,%s)')
    cur.executemany(sql, BOOKS)
    cn.commit()
    inserted = cur.rowcount
    cur.execute('SELECT COUNT(*) FROM books')
    total = cur.fetchone()[0]
    cur.close(); cn.close()
    print(f'Done — inserted {inserted} new books.  Total in library: {total}')
except mysql.connector.Error as e:
    print(f'ERROR: {e}')
    print('Tip: python add_books.py --password YOUR_MYSQL_PASSWORD')
    sys.exit(1)
