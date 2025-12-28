"""
Quick test script to check Neo4j connection and data
"""
from neo4j import GraphDatabase
import os
from dotenv import load_dotenv

# Load .env file
load_dotenv()

# Neo4j connection settings
NEO4J_URI = os.getenv('NEO4J_URI', 'neo4j://127.0.0.1:7687')
NEO4J_USER = os.getenv('NEO4J_USER', 'neo4j')
NEO4J_PASSWORD = os.getenv('NEO4J_PASSWORD')
NEO4J_DB = os.getenv('NEO4J_DB', 'instance1')

def test_neo4j():
    print("=" * 60)
    print("Testing Neo4j Connection and Data")
    print("=" * 60)
    print(f"\n🔗 Connecting to: {NEO4J_URI}")
    print(f"👤 User: {NEO4J_USER}")
    print(f"🗄️  Database: {NEO4J_DB}")
    
    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
    
    try:
        with driver.session(database=NEO4J_DB) as session:
            # Test connection
            result = session.run("RETURN 1 as test")
            print("\n✅ Connection successful!")
            
            # Get schema
            print("\n📋 Schema:")
            labels = session.run("CALL db.labels()").value()
            print(f"  Node Labels: {labels}")
            
            types = session.run("CALL db.relationshipTypes()").value()
            print(f"  Relationship Types: {types}")
            
            # Count nodes
            count_result = session.run("MATCH (n) RETURN count(n) as total")
            total = count_result.single()['total']
            print(f"\n📈 Total Nodes: {total}")
            
            if total > 0:
                # Show sample nodes
                print("\n🔍 Sample Nodes (first 5):")
                sample = session.run("MATCH (n) RETURN n LIMIT 5")
                for i, record in enumerate(sample, 1):
                    node = record['n']
                    print(f"  {i}. Labels: {list(node.labels)}, Properties: {dict(node)}")
                
                # Check for Person nodes specifically
                person_count = session.run("MATCH (n:Person) RETURN count(n) as total")
                person_total = person_count.single()['total']
                print(f"\n👤 Person Nodes: {person_total}")
                
                if person_total > 0:
                    print("\n👥 Sample Person Nodes:")
                    persons = session.run("MATCH (n:Person) RETURN n LIMIT 5")
                    for i, record in enumerate(persons, 1):
                        person = record['n']
                        print(f"  {i}. {dict(person)}")
                        
                # Try to find Nishant specifically
                print("\n🔎 Searching for 'Nishant':")
                nishant = session.run("MATCH (n:Person {name: 'Nishant'}) RETURN n")
                nishant_results = list(nishant)
                if nishant_results:
                    print(f"  ✅ Found {len(nishant_results)} node(s):")
                    for record in nishant_results:
                        print(f"    {dict(record['n'])}")
                else:
                    print("  ❌ No 'Nishant' node found with exact match")
                    
                    # Try case-insensitive search
                    print("\n🔎 Trying case-insensitive search:")
                    nishant_ci = session.run("MATCH (n:Person) WHERE toLower(n.name) CONTAINS 'nishant' RETURN n")
                    ci_results = list(nishant_ci)
                    if ci_results:
                        print(f"  ✅ Found {len(ci_results)} node(s):")
                        for record in ci_results:
                            print(f"    {dict(record['n'])}")
                    else:
                        print("  ❌ No nodes containing 'nishant' found")
                        
                        # Show all person names
                        print("\n📝 All Person names in database:")
                        all_names = session.run("MATCH (n:Person) RETURN n.name as name LIMIT 20")
                        names = [record['name'] for record in all_names]
                        print(f"  {names}")
            else:
                print("\n⚠️  Database is empty!")
                
    except Exception as e:
        print(f"\n❌ Error: {str(e)}")
        import traceback
        traceback.print_exc()
    finally:
        driver.close()
    
    print("\n" + "=" * 60)

if __name__ == "__main__":
    test_neo4j()
