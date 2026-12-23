BEGIN TRANSACTION;
CREATE TABLE app_tokens(
        token TEXT PRIMARY KEY, user_id INTEGER, expires_at INTEGER);
CREATE TABLE auth_requests(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER, nick TEXT, code TEXT,
        status TEXT DEFAULT 'pending', token TEXT,
        created INTEGER DEFAULT 0, expires_at INTEGER DEFAULT 0);
CREATE TABLE balance_history(id INTEGER PRIMARY KEY,uid INTEGER,delta INTEGER,total INTEGER,ts INTEGER);
CREATE TABLE bets(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER, game TEXT, bet INTEGER, result INTEGER,
        detail TEXT, ts INTEGER DEFAULT 0);
CREATE TABLE bonus_days(
        uid INTEGER, day INTEGER, loss INTEGER, rate INTEGER,
        PRIMARY KEY(uid,day));
CREATE TABLE bonus_ledger(
        id INTEGER PRIMARY KEY, uid INTEGER, kind TEXT, source TEXT,
        amount INTEGER NOT NULL, ts INTEGER, UNIQUE(uid,kind,source));
CREATE TABLE bonus_profile(
        uid INTEGER PRIMARY KEY, code TEXT UNIQUE, inviter INTEGER CHECK(inviter<>uid),
        tier INTEGER NOT NULL DEFAULT 0);
CREATE TABLE bonus_ref_events(
        seq INTEGER PRIMARY KEY, uid INTEGER NOT NULL, deposit INTEGER UNIQUE NOT NULL,
        total INTEGER NOT NULL, cutoff INTEGER NOT NULL, rate INTEGER NOT NULL, peak INTEGER);
CREATE TABLE bonus_wallet(
        uid INTEGER, kind TEXT, amount INTEGER DEFAULT 0, claimed INTEGER DEFAULT 0,
        PRIMARY KEY(uid,kind));
CREATE TABLE deposits(id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, amount_gram REAL, rub INTEGER, status TEXT DEFAULT 'pending', created INTEGER DEFAULT 0, done_ts INTEGER DEFAULT 0, keeper_tx_id TEXT DEFAULT '', keeper_peer_id TEXT DEFAULT '', keeper_peer_name TEXT DEFAULT '');
CREATE TABLE donations(owned_gift_id TEXT PRIMARY KEY, sender_id INTEGER, sender_username TEXT, sender_name TEXT, gift_title TEXT, gift_number INTEGER, chips INTEGER, ts INTEGER);
CREATE TABLE forge_orders(
        id TEXT PRIMARY KEY, uid INTEGER NOT NULL, created INTEGER NOT NULL,
        plan TEXT NOT NULL, finished INTEGER, prize TEXT, retired TEXT, awarded TEXT);
CREATE TABLE gift_stock_items(
        owned_gift_id TEXT PRIMARY KEY,
        gift_id TEXT NOT NULL,
        user_id INTEGER,
        status TEXT NOT NULL DEFAULT 'available',
        gift_json TEXT NOT NULL DEFAULT '{}',
        updated INTEGER DEFAULT 0);
CREATE TABLE gifts_catalog(
        gift_id TEXT PRIMARY KEY, stars INTEGER, emoji TEXT,
        price_rub INTEGER DEFAULT 0, updated INTEGER DEFAULT 0, has_img INTEGER DEFAULT 0, total_count INTEGER DEFAULT 0, remaining_count INTEGER DEFAULT 0, manual_price INTEGER DEFAULT 0, remote_count INTEGER DEFAULT 0, reserved_count INTEGER DEFAULT 0, appearance TEXT DEFAULT '{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000146',150,'🎁',300,0,1,3000,0,300,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000145',500,'🎁',20000,0,1,50,0,20000,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000144',150,'🎁',600,0,1,2000,0,600,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000143',1000,'🎁',1888,0,1,400,0,1888,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000142',350,'🎁',750,0,1,1200,0,750,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000141',250,'🎁',500,0,1,1500,0,500,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000140',100,'🎁',390,0,1,4000,0,390,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000139',100,'🎁',300,0,1,2500,0,300,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000112',50,'🎁',50,0,1,0,0,0,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000094',15,'🎁',15,0,1,0,0,0,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000006',15,'🎁',15,0,1,0,0,0,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000095',25,'🎁',25,0,1,0,0,0,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000096',25,'🎁',25,0,1,0,0,0,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000063',50,'🎁',50,0,1,0,0,0,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000097',50,'🎁',50,0,1,0,0,0,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000098',50,'🎁',50,0,1,0,0,0,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000099',100,'🎁',100,0,1,0,0,0,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000062',100,'🎁',100,0,1,0,0,0,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000034',100,'🎁',100,0,1,0,0,0,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000100',50,'🎁',50,0,1,0,0,0,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000013',50,'🎁',50,0,1,0,0,0,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000135',150,'🎁',750,0,1,2000,0,750,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000134',450,'🎁',633,0,1,500,0,633,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000133',350,'🎁',700,0,1,800,0,700,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000132',350,'🎁',2333,0,1,200,0,2333,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000131',100,'🎁',2500,0,1,1200,0,2500,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000130',500,'🎁',1800,0,1,300,0,1800,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000129',200,'🎁',1500,0,1,800,0,1500,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000127',100,'🎁',2900,0,1,800,0,2900,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000126',2000,'🎁',17000,0,1,60,0,17000,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000124',75,'🎁',444,0,1,2000,0,444,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000123',75,'🎁',3434,0,1,1000,0,3434,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000122',250,'🎁',1850,0,1,400,0,1850,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000121',75,'🎁',1999,0,1,1000,0,1999,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000120',500,'🎁',14000,0,1,100,0,14000,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000119',75,'🎁',590,0,1,2000,0,590,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000117',1000,'🎁',14000,0,1,80,0,14000,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000118',300,'🎁',1375,0,1,400,0,1375,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000114',250,'🎁',1999,0,1,600,0,1999,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000115',600,'🎁',2000,0,1,200,0,2000,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000113',500,'🎁',35000,0,1,40,0,35000,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000111',200,'🎁',3500,0,1,400,0,3500,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000110',500,'🎁',6000,0,1,100,0,6000,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000128',75,'🎁',950,0,1,2500,0,950,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000125',250,'🎁',3500,0,1,400,0,3500,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000116',150,'🎁',549,0,1,1000,0,549,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000109',200,'🎁',1250,0,1,300,0,1250,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000108',75,'🎁',1700,0,1,400,0,1700,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000107',150,'🎁',1350,0,1,1000,0,1350,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000106',150,'🎁',4500,0,1,250,0,4500,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000105',100,'🎁',1900,0,1,500,0,1900,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000104',4000,'🎁',35000,0,1,40,0,35000,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000103',100,'🎁',1500,0,1,100,0,1500,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000102',300,'🎁',2500,0,1,200,0,2500,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000101',100,'🎁',1050,0,1,1000,0,1050,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000093',500,'🎁',10000,0,1,50,0,10000,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000092',500,'🎁',8585,0,1,60,0,8585,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000091',50,'🎁',3333,0,1,200,0,3333,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000090',2500,'🎁',23000,0,1,100,0,23000,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000089',350,'🎁',3333,0,1,500,0,3333,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000088',500,'🎁',14000,0,1,100,0,14000,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000087',150,'🎁',999,0,1,500,0,999,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000086',250,'🎁',20000,0,1,120,0,20000,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000084',100,'🎁',1000,0,1,500,0,1000,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000080',50,'🎁',5000,0,1,400,0,5000,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000079',15,'🎁',2222,0,1,400,0,2222,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000078',100,'🎁',999,0,1,200,0,999,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000077',150,'🎁',4444,0,1,1000,0,4444,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000076',50,'🎁',4111,0,1,200,0,4111,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000075',10,'🎁',5500,0,1,200,0,5500,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000073',100,'🎁',4000,0,1,150,0,4000,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000072',50,'🎁',4111,0,1,250,0,4111,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000070',1000,'🎁',12500,0,1,100,0,12500,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000069',75,'🎁',9000,0,1,251,0,9000,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000068',150,'🎁',1250,0,1,250,0,1250,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000067',200,'🎁',10000,0,1,200,0,10000,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000066',100,'🎁',5000,0,1,300,0,5000,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000064',500,'🎁',5000,0,1,60,0,5000,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000061',50000,'🎁',35000,0,1,1,0,35000,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000060',10000,'🎁',10000,0,1,1,0,10000,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000059',250,'🎁',35000,0,1,70,0,35000,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000058',1000,'🎁',35000,0,1,30,0,35000,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000057',50,'🎁',7000,0,1,150,0,7000,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000055',750,'🎁',11000,0,1,80,0,11000,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000053',1000,'🎁',9000,0,1,50,0,9000,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000051',500,'🎁',21000,0,1,60,0,21000,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000048',10,'🎁',2300,0,1,250,0,2300,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000047',25,'🎁',2000,0,1,300,0,2000,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000046',15,'🎁',9000,0,1,250,0,9000,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000045',20,'🎁',1500,0,1,400,0,1500,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000044',100,'🎁',15500,0,1,100,0,15500,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000043',50,'🎁',3100,0,1,150,0,3100,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000042',30,'🎁',3500,0,1,300,0,3500,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000041',25,'🎁',3000,0,1,300,0,3000,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000040',25,'🎁',4444,0,1,200,0,4444,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000039',25,'🎁',5200,0,1,150,0,5200,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000038',25,'🎁',5000,0,1,250,0,5000,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000037',10,'🎁',4500,0,1,200,0,4500,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000035',25,'🎁',11111,0,1,50,0,11111,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000033',15,'🎁',10000,0,1,80,0,10000,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000032',50,'🎁',6500,0,1,100,0,6500,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000031',25,'🎁',6999,0,1,450,0,6999,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000030',15,'🎁',2400,0,1,600,0,2400,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000029',25,'🎁',7000,0,1,150,0,7000,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000009',15,'🎁',16000,0,1,100,0,16000,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000005',25,'🎁',12000,0,1,150,0,12000,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000004',50,'🎁',3499,0,1,100,0,3499,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000003',10,'🎁',2222,0,1,200,0,2222,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000152',200,'🎁',200,0,1,1500,0,200,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000150',2500,'🎁',1900,0,1,200,0,1900,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000151',250,'🎁',300,0,1,2000,0,300,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000148',1500,'🎁',1905,0,1,400,0,1905,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000147',300,'🎁',300,0,1,1500,0,300,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000999',0,'🎁',0,0,0,0,0,0,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000154',2000,'🎁',2000,0,0,100,0,0,0,0,'{}');
INSERT INTO "gifts_catalog" VALUES('9000000000000153',100,'🎁',100,0,0,2000,0,0,0,0,'{}');
CREATE TABLE gifts_market(gift_id TEXT PRIMARY KEY, slug TEXT, name TEXT, floor_gram REAL DEFAULT 0, floor_usd REAL DEFAULT 0, price_rub INTEGER DEFAULT 0, ts INTEGER DEFAULT 0);
CREATE TABLE help_drafts(uid INTEGER PRIMARY KEY,topic TEXT,body TEXT,ts INTEGER,revision TEXT);
CREATE TABLE help_tickets(id INTEGER PRIMARY KEY,uid INTEGER,topic TEXT,body TEXT,
        created INTEGER,answer TEXT,actor INTEGER,closed INTEGER,notice INTEGER);
CREATE TABLE hidden_gifts(gift_id TEXT PRIMARY KEY);
INSERT INTO "hidden_gifts" VALUES('9000000000000006');
INSERT INTO "hidden_gifts" VALUES('9000000000000098');
INSERT INTO "hidden_gifts" VALUES('9000000000000999');
INSERT INTO "hidden_gifts" VALUES('9000000000000013');
INSERT INTO "hidden_gifts" VALUES('9000000000000094');
INSERT INTO "hidden_gifts" VALUES('9000000000000034');
INSERT INTO "hidden_gifts" VALUES('9000000000000095');
INSERT INTO "hidden_gifts" VALUES('9000000000000099');
INSERT INTO "hidden_gifts" VALUES('9000000000000096');
INSERT INTO "hidden_gifts" VALUES('9000000000000097');
INSERT INTO "hidden_gifts" VALUES('9000000000000100');
INSERT INTO "hidden_gifts" VALUES('9000000000000060');
INSERT INTO "hidden_gifts" VALUES('9000000000000062');
INSERT INTO "hidden_gifts" VALUES('9000000000000063');
INSERT INTO "hidden_gifts" VALUES('9000000000000112');
CREATE TABLE inventory(
        user_id INTEGER, item TEXT, count INTEGER DEFAULT 1,
        PRIMARY KEY(user_id, item));
CREATE TABLE keeper_held(
            deposit INTEGER PRIMARY KEY, tx TEXT UNIQUE NOT NULL, peer TEXT NOT NULL);
CREATE TABLE moderators(uid INTEGER PRIMARY KEY, actor INTEGER, created INTEGER);
CREATE TABLE nft_intents(
        uid INTEGER, gid TEXT, serial INTEGER, created INTEGER,
        PRIMARY KEY(uid,gid,serial));
CREATE TABLE nft_receipts(
        id INTEGER PRIMARY KEY, owned TEXT UNIQUE NOT NULL, gid TEXT NOT NULL,
        serial INTEGER, sender INTEGER, nick TEXT, sent INTEGER, created INTEGER,
        state TEXT NOT NULL, reason TEXT, recipient INTEGER, reviewer INTEGER, resolved INTEGER);
CREATE TABLE notices(id INTEGER PRIMARY KEY,uid INTEGER NOT NULL,body TEXT,
        attempts INTEGER DEFAULT 0,due INTEGER DEFAULT 0,sent INTEGER);
CREATE TABLE payment_changes(
            id INTEGER PRIMARY KEY, ts INTEGER, actor INTEGER, operation TEXT, paused INTEGER);
CREATE TABLE players(
        user_id INTEGER PRIMARY KEY, name TEXT, nick TEXT,
        balance INTEGER DEFAULT 0, blocked INTEGER DEFAULT 0,
        games_played INTEGER DEFAULT 0, games_won INTEGER DEFAULT 0,
        earned_total INTEGER DEFAULT 0, lost_total INTEGER DEFAULT 0,
        created INTEGER DEFAULT 0, freeze_dep INTEGER DEFAULT 0, freeze_wd INTEGER DEFAULT 0, win_chance REAL DEFAULT 100, keeper_address TEXT DEFAULT '');
CREATE TABLE prize_sales(
      id INTEGER PRIMARY KEY, uid INTEGER, gid TEXT, owned TEXT, origin TEXT, amount INTEGER, ts INTEGER);
CREATE TABLE role_changes(actor INTEGER,uid INTEGER,enabled INTEGER,ts INTEGER);
CREATE TABLE sale_prizes(
      owned TEXT PRIMARY KEY, uid INTEGER NOT NULL, gid TEXT NOT NULL, origin TEXT NOT NULL);
CREATE TABLE settings(key TEXT PRIMARY KEY, value TEXT);
INSERT INTO "settings" VALUES('slots_symbols','{"rush": {"regular": ["9000000000000075", "9000000000000041", "9000000000000080", "9000000000000139", "9000000000000144", "9000000000000125", "9000000000000092", "9000000000000061"], "special": "9000000000000048", "wild": "9000000000000061"}, "redo": {"regular": ["9000000000000075", "9000000000000041", "9000000000000080", "9000000000000139", "9000000000000144", "9000000000000125", "9000000000000092", "9000000000000061"], "special": "9000000000000060", "wild": null}}');
INSERT INTO "settings" VALUES('crash_step','0.25');
INSERT INTO "settings" VALUES('scratch_price','50');
INSERT INTO "settings" VALUES('deposit_fee','2');
INSERT INTO "settings" VALUES('case_chance','100.0');
INSERT INTO "settings" VALUES('slots_chance','100.0');
INSERT INTO "settings" VALUES('crash_chance','100.0');
INSERT INTO "settings" VALUES('scratch_chance','100.0');
INSERT INTO "settings" VALUES('upgrade_chance','100.0');
INSERT INTO "settings" VALUES('stars_economy_v1','1797204678');
INSERT INTO "settings" VALUES('gift_names_override','{"9000000000000003": "Candy Cane", "9000000000000004": "Big Year", "9000000000000005": "Pet Snake", "9000000000000006": "May Bear", "9000000000000009": "New Year''s Bear", "9000000000000013": "Bandana Bear", "9000000000000029": "Restless Jar", "9000000000000031": "Swag Bag", "9000000000000033": "Crystal Ball", "9000000000000034": "Ion Gem", "9000000000000035": "Eternal Rose", "9000000000000038": "Skull Flower", "9000000000000040": "Ice Cream Bar", "9000000000000041": "Liberty Figure", "9000000000000042": "Jack in the box", "9000000000000044": "Bling Binky", "9000000000000045": "Easter Egg", "9000000000000047": "Lunar Snake", "9000000000000048": "Snow Mittens", "9000000000000051": "Scared Cat", "9000000000000053": "Astral Shard", "9000000000000058": "Loot Bag", "9000000000000059": "Love Potion", "9000000000000061": "Precious Peach", "9000000000000062": "Diamond Ring", "9000000000000063": "Easter Cake", "9000000000000064": "Perfume Bottle", "9000000000000066": "Clover Pin", "9000000000000067": "Stellar Rocket", "9000000000000068": "Witch Hat", "9000000000000072": "Flying Broom", "9000000000000075": "Xmas Stocking", "9000000000000077": "Desk Calendar", "9000000000000078": "Faith Amulet", "9000000000000079": "Party Sparkler", "9000000000000086": "Sharp Tongue", "9000000000000087": "Pool Float", "9000000000000088": "Golden Toilet", "9000000000000090": "Resistance Dog", "9000000000000092": "Vintage Cigar", "9000000000000093": "Durov''s Glasses", "9000000000000095": "Gift Box", "9000000000000099": "Intelligence Cup", "9000000000000103": "Surge Board", "9000000000000112": "Zombie Bear", "9000000000000113": "Myth Mask", "9000000000000117": "Neko Helmet", "9000000000000119": "Holiday Drink", "9000000000000123": "Spy Agaric", "9000000000000125": "Liberty Figure", "9000000000000128": "Tama Gadget", "9000000000000129": "Input Key", "9000000000000135": "Berry Box", "9000000000000140": "Winter Wreath", "9000000000000142": "Bunny Muffin", "9000000000000143": "Toy Bear", "9000000000000145": "Hoarse Horse", "9000000000000150": "Mini Oscar", "9000000000000043": "Instant Ramen", "9000000000000032": "Papakha", "9000000000000037": "Vice Cream", "9000000000000144": "Trapped Heart", "9000000000000030": "Snoop Dogg", "9000000000000039": "Magic Potion", "9000000000000046": "Bow Tie", "9000000000000057": "Spiced Wine", "9000000000000060": "Durov''s Cap", "9000000000000069": "Snow Globe", "9000000000000070": "Ionic Dryer", "9000000000000073": "Love Candle", "9000000000000076": "Dessert", "9000000000000080": "Jester Hat", "9000000000000084": "Intelligence Cup", "9000000000000089": "Homemade Cake", "9000000000000091": "Cactus", "9000000000000094": "Heart", "9000000000000096": "Rose", "9000000000000097": "Lush Bouquet", "9000000000000098": "Toy Rocket", "9000000000000100": "Champagne", "9000000000000101": "Jelly Bunny", "9000000000000102": "Mood Pack", "9000000000000104": "Precious Peach", "9000000000000105": "Fresh Socks", "9000000000000106": "Earbuds", "9000000000000107": "BDay Candle", "9000000000000108": "Hypno Lollipop", "9000000000000109": "Flower Cookie", "9000000000000110": "Top Hat", "9000000000000111": "Light Sword", "9000000000000114": "Mad Pumpkin", "9000000000000115": "Electric Skull", "9000000000000116": "Ginger Cookie", "9000000000000118": "Spring Basket", "9000000000000120": "Gem Signet", "9000000000000121": "Lol Pop", "9000000000000122": "Pretty Posy", "9000000000000124": "Cookie Heart", "9000000000000126": "Nail Bracelet", "9000000000000127": "Star Notepad", "9000000000000130": "Timeless Book", "9000000000000131": "Eternal Candle", "9000000000000132": "Llama", "9000000000000133": "Jolly Chimp", "9000000000000134": "Joyful Bundle", "9000000000000139": "Hex Pot", "9000000000000141": "Hanging Star", "9000000000000146": "Mirage Lamp", "9000000000000147": "Gold Chain", "9000000000000148": "UFC Strike", "9000000000000151": "Eye Bone", "9000000000000152": "Santa Hat", "9000000000000055": "Tiffany Box", "9000000000000999": "Mystery Gift"}');
INSERT INTO "settings" VALUES('gift_titles','{"9000000000000124": "cookies", "9000000000000060": "Cap 5", "9000000000000126": "Cartier", "9000000000000046": "Bow Tie", "9000000000000132": "capybara", "9000000000000047": "snek", "9000000000000078": "General", "9000000000000006": "Teddy Bear", "9000000000000127": "notebook 2", "9000000000000101": "jelly", "9000000000000090": "002_DOG", "9000000000000130": "unipedia ren12", "9000000000000141": "star", "9000000000000114": "Композиция 1", "9000000000000070": "dyson", "9000000000000075": "newyear''s_boot", "9000000000000098": "🚀 Rocket (@owlhug, @mojlodets)", "9000000000000055": "Tiffany", "9000000000000122": "Pretty Posy", "9000000000000030": "Snoop Dogg", "9000000000000040": "Ice Cream MAIN 2", "9000000000000003": "Candy", "9000000000000105": "socks", "9000000000000144": "heart round", "9000000000000086": "12- pur", "9000000000000038": "9_flower skull_clean", "9000000000000057": "mulled wine", "9000000000000053": "crystall 6", "9000000000000042": "GENERAL", "9000000000000111": "Light Saber", "9000000000000034": "CRYSTALL", "9000000000000118": "Easter Bunny", "9000000000000152": "Santa Hat", "9000000000000110": "Top Hat 0", "9000000000000094": "10_BOW", "9000000000000088": "Golden throne", "9000000000000147": "General", "9000000000000097": "Bouquet", "9000000000000106": "earphns", "9000000000000121": "Lollipop (@syrreel) 5", "9000000000000093": "samolet est\"", "9000000000000031": "Package", "9000000000000063": "cake 3", "9000000000000035": "🥀", "9000000000000092": "Cigaro", "9000000000000134": "Joyful Bundle", "9000000000000069": "Snejniy Shar 3", "9000000000000102": "Backpack", "9000000000000120": "RING ORIGINS", "9000000000000087": "flamingo", "9000000000000066": "cl", "9000000000000064": "Chanel", "9000000000000058": "Hermes Bag 81", "9000000000000116": "Gingerbread man", "9000000000000079": "Sparkler", "9000000000000133": "Monkey Origins", "9000000000000073": "candle-2", "9000000000000148": "UFC Strike", "9000000000000151": "Evil Eye", "9000000000000139": "Hex Pot", "9000000000000146": "Mirage Lamp", "9000000000000150": "Mini Oscar"}');
INSERT INTO "settings" VALUES('pause_deposits','1');
INSERT INTO "settings" VALUES('pause_withdrawals','1');
CREATE TABLE star_upgrades(
        uid INTEGER NOT NULL, request_id TEXT NOT NULL, stake INTEGER NOT NULL,
        target INTEGER NOT NULL, chance_ticks INTEGER NOT NULL, roll_ticks INTEGER NOT NULL,
        created INTEGER NOT NULL, PRIMARY KEY(uid,request_id));
CREATE TABLE star_withdrawals(id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, address TEXT NOT NULL, peer_id TEXT, amount INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'processing', transfer_id TEXT, idempotency_key TEXT UNIQUE, error TEXT, created INTEGER NOT NULL, finished INTEGER DEFAULT 0);
CREATE TABLE upgrade_rounds(id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, stake TEXT, target TEXT, stake_price INTEGER, target_price INTEGER, chance REAL, server_seed TEXT, server_hash TEXT, client_seed TEXT, status TEXT DEFAULT 'pending', win INTEGER, roll REAL, ts INTEGER, settled_ts INTEGER, no_reserve INTEGER DEFAULT 0, target_owned TEXT);
CREATE TABLE withdraw_orders(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER, gift_id TEXT, price_rub INTEGER,
        status TEXT DEFAULT 'pending', created INTEGER DEFAULT 0, sent INTEGER DEFAULT 0);
CREATE VIEW visible_gifts AS SELECT * FROM gifts_catalog
                    WHERE gift_id NOT IN (SELECT gift_id FROM hidden_gifts);
CREATE VIEW visible_inventory AS SELECT * FROM inventory
                    WHERE item NOT IN (SELECT gift_id FROM hidden_gifts);
CREATE INDEX idx_gift_stock_available
        ON gift_stock_items(gift_id, status, user_id);
CREATE INDEX idx_star_withdrawals_user ON star_withdrawals(user_id,id);
CREATE UNIQUE INDEX idx_deposits_keeper_tx ON deposits(keeper_tx_id) WHERE keeper_tx_id<>'';
CREATE INDEX bonus_inviter ON bonus_profile(inviter);
CREATE INDEX bonus_ref_order ON bonus_ref_events(uid,seq);
CREATE INDEX bonus_ref_waiting ON bonus_ref_events(uid) WHERE peak IS NULL;
CREATE INDEX bonus_due ON bonus_days(day);
CREATE INDEX bonus_history ON bonus_ledger(uid,id);
CREATE INDEX bonus_deposits ON deposits(user_id,status);
CREATE INDEX forge_user ON forge_orders(uid,finished);
CREATE INDEX nft_serial ON nft_receipts(gid,serial);
CREATE INDEX nft_history ON nft_receipts(recipient,id);
CREATE INDEX help_person ON help_tickets(uid,created);
CREATE INDEX notice_due ON notices(sent,due);
CREATE INDEX notice_recipient ON notices(uid,id) WHERE sent IS NULL;
CREATE INDEX player_games ON bets(user_id,id);
CREATE INDEX balance_owner ON balance_history(uid,id);
CREATE INDEX sale_owner ON sale_prizes(uid,gid);
CREATE TRIGGER bonus_post AFTER INSERT ON bonus_ledger BEGIN
        INSERT INTO bonus_wallet(uid,kind,amount,claimed)
        VALUES(NEW.uid,NEW.kind,NEW.amount,CASE WHEN NEW.amount<0 THEN NEW.ts ELSE 0 END)
        ON CONFLICT(uid,kind) DO UPDATE SET amount=amount+NEW.amount,
        claimed=MAX(claimed,excluded.claimed);
    END;
CREATE TRIGGER staff_balance AFTER UPDATE OF balance ON players
    WHEN NEW.balance<>OLD.balance AND NEW.user_id<>777000777 BEGIN
        INSERT INTO balance_history(uid,delta,total,ts) VALUES(NEW.user_id,NEW.balance-OLD.balance,NEW.balance,strftime('%s','now'));
    END;
CREATE TRIGGER notice_blocked AFTER UPDATE OF blocked ON players
            WHEN NEW.user_id>0 AND NEW.user_id<>777000777 AND (COALESCE(OLD.blocked,0)<>NEW.blocked)
            BEGIN INSERT INTO notices(uid,body) VALUES(NEW.user_id,'Аккаунт ' || CASE WHEN NEW.blocked=1 THEN 'заблокирован. Для обращения в поддержку отправь /support' ELSE 'разблокирован.' END); END;
CREATE TRIGGER notice_freeze_dep AFTER UPDATE OF freeze_dep ON players
            WHEN NEW.user_id>0 AND NEW.user_id<>777000777 AND (COALESCE(OLD.freeze_dep,0)<>NEW.freeze_dep)
            BEGIN INSERT INTO notices(uid,body) VALUES(NEW.user_id,'Ввод средств ' || CASE WHEN NEW.freeze_dep=1 THEN 'заблокирован. Для обращения в поддержку отправь /support' ELSE 'разблокирован.' END); END;
CREATE TRIGGER notice_freeze_wd AFTER UPDATE OF freeze_wd ON players
            WHEN NEW.user_id>0 AND NEW.user_id<>777000777 AND (COALESCE(OLD.freeze_wd,0)<>NEW.freeze_wd)
            BEGIN INSERT INTO notices(uid,body) VALUES(NEW.user_id,'Вывод средств ' || CASE WHEN NEW.freeze_wd=1 THEN 'заблокирован. Для обращения в поддержку отправь /support' ELSE 'разблокирован.' END); END;
CREATE TRIGGER notice_deposit AFTER UPDATE OF status ON deposits
            WHEN NEW.user_id>0 AND NEW.user_id<>777000777 AND (NEW.status='done' AND OLD.status IS NOT NEW.status)
            BEGIN INSERT INTO notices(uid,body) VALUES(NEW.user_id,'💳 Пополнение №'||NEW.id||' зачислено. +'||NEW.rub||' ⭐'); END;
CREATE TRIGGER notice_stars AFTER UPDATE OF status,error ON star_withdrawals
            WHEN NEW.user_id>0 AND NEW.user_id<>777000777 AND ((NEW.status<>OLD.status AND NEW.status IN ('failed','sent'))
            OR (NEW.status='processing' AND NEW.error='status_unknown' AND OLD.error IS NOT NEW.error))
            BEGIN INSERT INTO notices(uid,body) VALUES(NEW.user_id,'Вывод №'||NEW.id||' · '||NEW.amount||' ⭐'||char(10)||CASE NEW.status
            WHEN 'sent' THEN 'Отправлено через Keeper.' WHEN 'failed' THEN 'Не выполнен. Stars возвращены на баланс.'
            ELSE 'Проверяем статус в Keeper. Не повторяй вывод.' END); END;
CREATE TRIGGER notice_gift_request AFTER INSERT ON withdraw_orders
            WHEN NEW.user_id>0 AND NEW.user_id<>777000777 AND (NEW.status='pending')
            BEGIN INSERT INTO notices(uid,body) VALUES(NEW.user_id,'📤 Заявка №'||NEW.id||' на вывод NFT принята.'); END;
CREATE TRIGGER notice_gift_status AFTER UPDATE OF status ON withdraw_orders
            WHEN NEW.user_id>0 AND NEW.user_id<>777000777 AND (NEW.status<>OLD.status AND NEW.status IN ('sent','declined','approved','error','uncertain'))
            BEGIN INSERT INTO notices(uid,body) VALUES(NEW.user_id,'Вывод NFT №'||NEW.id||' · '||CASE NEW.status WHEN 'sent' THEN 'Подарок отправлен.'
            WHEN 'approved' THEN 'Одобрено. Ожидай отправки.' WHEN 'declined' THEN 'Заявка отклонена.'
            WHEN 'error' THEN 'Ошибка отправки. Обратись в /support' ELSE 'Проверяем передачу. Не повторяй вывод.' END); END;
CREATE TRIGGER notice_nft AFTER UPDATE OF state ON nft_receipts
            WHEN NEW.recipient>0 AND NEW.recipient<>777000777 AND (NEW.state='credited' AND OLD.state IS NOT NEW.state)
            BEGIN INSERT INTO notices(uid,body) VALUES(NEW.recipient,'🎁 NFT '||COALESCE('#'||NEW.serial,'')||' зачислен в инвентарь. Пополнение №'||NEW.id||'.'); END;
CREATE TRIGGER clear_sale_prize AFTER UPDATE ON gift_stock_items
    WHEN OLD.user_id IS NOT NULL AND (NEW.user_id IS NOT OLD.user_id OR NEW.gift_id<>OLD.gift_id
         OR NEW.status NOT IN ('reserved','missing'))
    BEGIN DELETE FROM sale_prizes WHERE owned=OLD.owned_gift_id; END;
CREATE TRIGGER delete_sale_prize AFTER DELETE ON gift_stock_items
    BEGIN DELETE FROM sale_prizes WHERE owned=OLD.owned_gift_id; END;
DELETE FROM "sqlite_sequence";
COMMIT;
