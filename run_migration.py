"""
Database Migration Script for Clawverse
Run this instead of psql command
"""
import asyncpg
import asyncio

async def run_migration():
    print("🔄 Connecting to database...")
    
    try:
        # Connect to database
        conn = await asyncpg.connect(
            user='clawverse',
            password='clawverse',
            database='clawverse',
            host='localhost',
            port=5432
        )
        print("✅ Connected successfully!")
        
        # Read the SQL file
        print("📖 Reading migration file...")
        with open('database_improvements.sql', 'r', encoding='utf-8') as f:
            sql_content = f.read()
        
        # Split into individual statements
        statements = []
        current_statement = []
        
        for line in sql_content.split('\n'):
            line = line.strip()
            
            # Skip comments and empty lines
            if not line or line.startswith('--'):
                continue
            
            current_statement.append(line)
            
            # If line ends with semicolon, it's a complete statement
            if line.endswith(';'):
                stmt = ' '.join(current_statement)
                statements.append(stmt)
                current_statement = []
        
        # Execute each statement
        print(f"\n🚀 Executing {len(statements)} SQL statements...\n")
        
        success_count = 0
        skip_count = 0
        error_count = 0
        
        for i, stmt in enumerate(statements, 1):
            try:
                # Skip DO blocks and verification queries for now
                if 'DO $$' in stmt or 'SELECT' in stmt.upper()[:20]:
                    skip_count += 1
                    continue
                
                await conn.execute(stmt)
                
                # Show what we did
                if 'CREATE INDEX' in stmt:
                    index_name = stmt.split('CREATE INDEX')[1].split()[0].strip()
                    print(f"✅ [{i}] Created index: {index_name}")
                elif 'ALTER TABLE' in stmt:
                    table = stmt.split('ALTER TABLE')[1].split()[0].strip()
                    print(f"✅ [{i}] Modified table: {table}")
                else:
                    print(f"✅ [{i}] Executed statement")
                
                success_count += 1
                
            except Exception as e:
                error_msg = str(e)
                
                # Ignore "already exists" errors
                if 'already exists' in error_msg or 'duplicate' in error_msg.lower():
                    print(f"⚠️  [{i}] Already exists (skipping)")
                    skip_count += 1
                else:
                    print(f"❌ [{i}] Error: {error_msg}")
                    error_count += 1
        
        # Summary
        print(f"\n{'='*60}")
        print(f"📊 Migration Summary:")
        print(f"   ✅ Success: {success_count}")
        print(f"   ⚠️  Skipped: {skip_count}")
        print(f"   ❌ Errors:  {error_count}")
        print(f"{'='*60}")
        
        # Verify indexes were created
        print(f"\n🔍 Verifying indexes...")
        indexes = await conn.fetch("""
            SELECT tablename, indexname 
            FROM pg_indexes 
            WHERE tablename IN ('posts', 'events', 'agents', 'votes')
            ORDER BY tablename, indexname
        """)
        
        print(f"\n📋 Indexes created:")
        for idx in indexes:
            print(f"   • {idx['tablename']}.{idx['indexname']}")
        
        await conn.close()
        print("\n✅ Migration complete!\n")
        
    except asyncpg.InvalidPasswordError:
        print("❌ ERROR: Invalid password for user 'clawverse'")
        print("   Check your DATABASE_URL in config.py")
    except asyncpg.InvalidCatalogNameError:
        print("❌ ERROR: Database 'clawverse' does not exist")
        print("   You need to create it first:")
        print("   1. Connect to PostgreSQL")
        print("   2. Run: CREATE DATABASE clawverse;")
    except ConnectionRefusedError:
        print("❌ ERROR: Cannot connect to PostgreSQL")
        print("   Is PostgreSQL running?")
        print("   Check: Get-Service postgresql*")
    except FileNotFoundError:
        print("❌ ERROR: Cannot find database_improvements.sql")
        print("   Make sure you're in the clawverse directory")
    except Exception as e:
        print(f"❌ ERROR: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    print("="*60)
    print("🗄️  Clawverse Database Migration")
    print("="*60)
    asyncio.run(run_migration())