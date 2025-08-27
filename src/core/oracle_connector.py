import os
import oracledb
from contextlib import contextmanager
from typing import Optional
import logging

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class OracleConnector:
    def __init__(self, wallet_location: Optional[str] = None, 
                 wallet_password: Optional[str] = None,
                 connection_string: Optional[str] = None):
        """
        Initialize Oracle connector for Autonomous Database with wallet
        
        Args:
            wallet_location: Path to the wallet directory
            wallet_password: Wallet password (required if wallet has password)
            connection_string: TNS alias or full connection string
        """
        # Set wallet location (TNS_ADMIN)
        self.wallet_location = wallet_location or os.getenv('TNS_ADMIN')
        if not self.wallet_location:
            raise ValueError("Wallet location not provided. Set TNS_ADMIN environment variable or pass wallet_location parameter.")
        
        # Get wallet password
        self.wallet_password = wallet_password or os.getenv('WALLET_PASSWORD')
        if not self.wallet_password:
            logger.warning("No wallet password provided. This will fail if wallet is password-protected.")
        
        # Get credentials
        self.user = os.getenv('ORACLE_USER')
        self.password = os.getenv('ORACLE_PASSWORD')
        
        # Get DSN - MUST match your actual database service name
        self.dsn = connection_string or os.getenv('ORACLE_DSN')
        if not self.dsn:
            raise ValueError("Oracle DSN not provided. Set ORACLE_DSN environment variable or pass connection_string parameter.")
        
        if not self.user or not self.password:
            raise ValueError("Oracle credentials not provided. Set ORACLE_USER and ORACLE_PASSWORD environment variables.")
        
        # Set TNS_ADMIN environment variable for oracledb
        os.environ['TNS_ADMIN'] = self.wallet_location
        
        logger.info(f"Initialized connector for {self.dsn} with wallet at {self.wallet_location}")
    
    @contextmanager
    def get_connection(self):
        """Context manager for database connections"""
        conn = None
        try:
            # For password-protected wallets, we need to use the wallet_password
            conn = oracledb.connect(
                user=self.user,
                password=self.password,
                dsn=self.dsn,
                config_dir=self.wallet_location,
                wallet_location=self.wallet_location,
                wallet_password=self.wallet_password
            )
            
            yield conn
        except Exception as e:
            logger.error(f"Connection error: {str(e)}")
            raise
        finally:
            if conn:
                conn.close()
    
    def test_connection(self) -> bool:
        """Test database connection"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT 1 FROM DUAL")
                result = cursor.fetchone()
                cursor.close()
                return result[0] == 1
        except Exception as e:
            logger.error(f"Connection test failed: {e}")
            return False
    
    def get_database_version(self) -> str:
        """Get Oracle database version"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT BANNER_FULL FROM V$VERSION WHERE ROWNUM = 1")
            version = cursor.fetchone()[0]
            cursor.close()
            return version