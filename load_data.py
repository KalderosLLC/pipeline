#!/usr/bin/env python3

import json
import sqlite3
import logging
from pathlib import Path

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def create_database(db_path: str) -> sqlite3.Connection:
    """Create SQLite database and connection."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    logger.info(f"Connected to database: {db_path}")
    return conn


def create_table(conn: sqlite3.Connection) -> None:
    """Create normalized tables for entities, addresses, and pharmacies."""
    cursor = conn.cursor()
    
    # Create covered_entities table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS covered_entities (
            entity_id INTEGER PRIMARY KEY AUTOINCREMENT,
            id340B TEXT UNIQUE NOT NULL,
            ceId INTEGER,
            entityType TEXT,
            name TEXT,
            subName TEXT,
            participating TEXT,
            participatingStartDate TEXT,
            grantNumber TEXT,
            street_address_line1 TEXT,
            street_address_city TEXT,
            street_address_state TEXT,
            street_address_zip TEXT,
            billing_organization TEXT,
            billing_address_line1 TEXT,
            billing_city TEXT,
            billing_state TEXT,
            billing_zip TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # Create shipping_addresses table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS shipping_addresses (
            address_id INTEGER PRIMARY KEY AUTOINCREMENT,
            entity_id INTEGER NOT NULL,
            is340B_street_address BOOLEAN,
            address_line1 TEXT,
            address_line2 TEXT,
            city TEXT,
            state TEXT,
            zip TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (entity_id) REFERENCES covered_entities(entity_id)
        )
    ''')
    
    # Create contract_pharmacies table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS contract_pharmacies (
            pharmacy_record_id INTEGER PRIMARY KEY AUTOINCREMENT,
            entity_id INTEGER NOT NULL,
            pharmacy_name TEXT,
            contract_id INTEGER,
            pharmacy_id INTEGER,
            begin_date TEXT,
            termination_date TEXT,
            address_line1 TEXT,
            pharmacy_city TEXT,
            pharmacy_state TEXT,
            pharmacy_zip TEXT,
            phone_number TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (entity_id) REFERENCES covered_entities(entity_id)
        )
    ''')
    
    conn.commit()
    logger.info("Tables created: covered_entities, shipping_addresses, contract_pharmacies")


def load_data(db_path: str, json_file: str) -> None:
    """Load JSON data into normalized SQLite tables."""
    
    # Open database connection
    conn = create_database(db_path)
    
    try:
        # Create tables
        create_table(conn)
        
        # Read JSON file
        logger.info(f"Reading JSON file: {json_file}")
        with open(json_file, 'r') as f:
            data = json.load(f)
        
        # Extract covered entities
        entities = data.get('coveredEntities', [])
        logger.info(f"Found {len(entities)} entities to load")
        
        # Insert data
        cursor = conn.cursor()
        inserted_entities = 0
        inserted_addresses = 0
        inserted_pharmacies = 0
        skipped_count = 0
        
        for entity in entities:
            try:
                # Extract street address
                street_addr = entity.get('streetAddress', {})
                billing_addr = entity.get('billingAddress', {})
                
                # Insert into covered_entities
                cursor.execute('''
                    INSERT INTO covered_entities 
                    (id340B, ceId, entityType, name, subName, participating, 
                     participatingStartDate, grantNumber,
                     street_address_line1, street_address_city, street_address_state, street_address_zip,
                     billing_organization, billing_address_line1, billing_city, billing_state, billing_zip)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    entity.get('id340B'),
                    entity.get('ceId'),
                    entity.get('entityType'),
                    entity.get('name'),
                    entity.get('subName'),
                    entity.get('participating'),
                    entity.get('participatingStartDate'),
                    entity.get('grantNumber'),
                    street_addr.get('addressLine1'),
                    street_addr.get('city'),
                    street_addr.get('state'),
                    street_addr.get('zip'),
                    billing_addr.get('organization'),
                    billing_addr.get('addressLine1'),
                    billing_addr.get('city'),
                    billing_addr.get('state'),
                    billing_addr.get('zip')
                ))
                
                entity_id = cursor.lastrowid
                inserted_entities += 1
                
                # Insert shipping addresses
                shipping_addresses = entity.get('shippingAddresses', [])
                for addr in shipping_addresses:
                    cursor.execute('''
                        INSERT INTO shipping_addresses
                        (entity_id, is340B_street_address, address_line1, address_line2, city, state, zip)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                    ''', (
                        entity_id,
                        addr.get('is340BStreetAddress'),
                        addr.get('addressLine1'),
                        addr.get('addressLine2'),
                        addr.get('city'),
                        addr.get('state'),
                        addr.get('zip')
                    ))
                    inserted_addresses += 1
                
                # Insert contract pharmacies
                contract_pharmacies = entity.get('contractPharmacies', [])
                for pharmacy in contract_pharmacies:
                    pharmacy_addr = pharmacy.get('address', {})
                    cursor.execute('''
                        INSERT INTO contract_pharmacies
                        (entity_id, pharmacy_name, contract_id, pharmacy_id, begin_date, 
                         termination_date, address_line1, pharmacy_city, pharmacy_state, 
                         pharmacy_zip, phone_number)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ''', (
                        entity_id,
                        pharmacy.get('name'),
                        pharmacy.get('contractId'),
                        pharmacy.get('pharmacyId'),
                        pharmacy.get('beginDate'),
                        pharmacy.get('terminationDate'),
                        pharmacy_addr.get('addressLine1'),
                        pharmacy_addr.get('city'),
                        pharmacy_addr.get('state'),
                        pharmacy_addr.get('zip'),
                        pharmacy.get('phoneNumber')
                    ))
                    inserted_pharmacies += 1
                
                # Commit every 1000 entities
                if inserted_entities % 1000 == 0:
                    conn.commit()
                    logger.info(f"Inserted {inserted_entities} entities, {inserted_addresses} addresses, {inserted_pharmacies} pharmacies...")
                    
            except sqlite3.IntegrityError as e:
                skipped_count += 1
                logger.debug(f"Skipped duplicate or invalid record: {e}")
            except Exception as e:
                logger.error(f"Error inserting record: {e}")
                skipped_count += 1
        
        # Final commit
        conn.commit()
        logger.info(f"Data load complete!")
        logger.info(f"Entities: {inserted_entities}, Addresses: {inserted_addresses}, Pharmacies: {inserted_pharmacies}, Skipped: {skipped_count}")
        
        # Verify
        cursor.execute('SELECT COUNT(*) FROM covered_entities')
        entity_count = cursor.fetchone()[0]
        cursor.execute('SELECT COUNT(*) FROM shipping_addresses')
        address_count = cursor.fetchone()[0]
        cursor.execute('SELECT COUNT(*) FROM contract_pharmacies')
        pharmacy_count = cursor.fetchone()[0]
        
        logger.info(f"Database summary:")
        logger.info(f"  Covered Entities: {entity_count}")
        logger.info(f"  Shipping Addresses: {address_count}")
        logger.info(f"  Contract Pharmacies: {pharmacy_count}")
        
    except FileNotFoundError:
        logger.error(f"JSON file not found: {json_file}")
        raise
    except json.JSONDecodeError:
        logger.error(f"Invalid JSON file: {json_file}")
        raise
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        raise
    finally:
        conn.close()
        logger.info("Database connection closed")


if __name__ == '__main__':
    # Default paths
    db_path = '/app/covered_entities.db'
    json_file = '/app/data/COVERED_ENTITIES_DAILY_EXPORT.JSON'
    
    # Allow environment variable override
    import os
    db_path = os.getenv('DB_PATH', db_path)
    json_file = os.getenv('JSON_FILE', json_file)
    
    logger.info(f"Starting data load process...")
    logger.info(f"Database: {db_path}")
    logger.info(f"JSON file: {json_file}")
    
    load_data(db_path, json_file)
    logger.info("Process completed successfully!")
