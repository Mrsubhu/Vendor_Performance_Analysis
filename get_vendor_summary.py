
import mysql.connector
import pandas as pd
import logging
import os
from sqlalchemy import create_engine


# --------------------------------------------------
# 1. Create Logs folder
# --------------------------------------------------

os.makedirs("Logs", exist_ok=True)


# --------------------------------------------------
# 2. Configure Logging
# --------------------------------------------------

logging.basicConfig(
    filename="Logs/get_vendor_summary.log",
    level=logging.DEBUG,
    format="%(asctime)s - %(levelname)s - %(message)s",
    filemode="a"
)


# --------------------------------------------------
# 3. Create Vendor Summary
# --------------------------------------------------

def create_vendor_summary(conn):

    """
    This function merges different tables
    to create an overall vendor summary.
    """

    logging.info("Creating vendor summary...")

    vendor_sales_summary = pd.read_sql("""
    
        WITH FreightSummary AS (

            SELECT
                VendorNumber,
                SUM(Freight) AS FreightCost

            FROM vendor_invoice

            GROUP BY VendorNumber

        ),

        PurchaseSummary AS (

            SELECT
                p.VendorNumber,
                p.VendorName,
                p.Brand,
                p.Description,
                pp.PurchasePrice,
                pp.Price AS ActualPrice,
                pp.Volume,

                SUM(p.Quantity) AS TotalPurchaseQuantity,
                SUM(p.Dollars) AS TotalPurchaseDollars

            FROM purchases p

            JOIN purchase_prices pp
                ON p.Brand = pp.Brand

            WHERE pp.PurchasePrice > 0

            GROUP BY
                p.VendorNumber,
                p.VendorName,
                p.Brand,
                p.Description,
                pp.PurchasePrice,
                pp.Price,
                pp.Volume

        ),

        SalesSummary AS (

            SELECT
                VendorNo,
                Brand,

                SUM(SalesQuantity) AS TotalSalesQuantity,
                SUM(SalesDollars) AS TotalSalesDollars,
                SUM(SalesPrice) AS TotalSalesPrice,
                SUM(ExciseTax) AS TotalExciseTax

            FROM sales

            GROUP BY
                VendorNo,
                Brand

        )

        SELECT

            ps.VendorNumber,
            ps.VendorName,
            ps.Brand,
            ps.Description,
            ps.PurchasePrice,
            ps.ActualPrice,
            ps.Volume,

            ps.TotalPurchaseQuantity,
            ps.TotalPurchaseDollars,

            COALESCE(ss.TotalSalesQuantity, 0) AS TotalSalesQuantity,
            COALESCE(ss.TotalSalesDollars, 0) AS TotalSalesDollars,
            COALESCE(ss.TotalSalesPrice, 0) AS TotalSalesPrice,
            COALESCE(ss.TotalExciseTax, 0) AS TotalExciseTax,

            COALESCE(fs.FreightCost, 0) AS FreightCost

        FROM PurchaseSummary ps

        LEFT JOIN SalesSummary ss
            ON ps.VendorNumber = ss.VendorNo
            AND ps.Brand = ss.Brand

        LEFT JOIN FreightSummary fs
            ON ps.VendorNumber = fs.VendorNumber

        ORDER BY
            ps.TotalPurchaseDollars DESC

    """, conn)

    logging.info("Vendor summary created successfully.")

    return vendor_sales_summary


# --------------------------------------------------
# 4. Clean Data
# --------------------------------------------------

def clean_data(df):

    """
    This function cleans the data
    and creates additional analytical columns.
    """

    logging.info("Cleaning vendor summary data...")

    # Convert Volume into float
    df['Volume'] = pd.to_numeric(
        df['Volume'],
        errors='coerce'
    )

    # Fill missing values
    df.fillna(0, inplace=True)

    # Remove extra spaces
    df['VendorName'] = df['VendorName'].astype(str).str.strip()

    df['Description'] = df['Description'].astype(str).str.strip()

    # Create new analytical columns

    df['GrossProfit'] = (
        df['TotalSalesDollars'] -
        df['TotalPurchaseDollars']
    )

    df['ProfitMargin'] = (
        df['GrossProfit'] /
        df['TotalSalesDollars'].replace(0, pd.NA)
    ) * 100

    df['StockTurnover'] = (
        df['TotalSalesQuantity'] /
        df['TotalPurchaseQuantity'].replace(0, pd.NA)
    )

    df['SalesToPurchaseRatio'] = (
        df['TotalSalesDollars'] /
        df['TotalPurchaseDollars'].replace(0, pd.NA)
    )

    # Replace division-related missing values with 0
    df.fillna(0, inplace=True)

    logging.info("Data cleaning completed.")

    return df


# --------------------------------------------------
# 5. Ingest Data into Database
# --------------------------------------------------

def ingest_db(df, table_name, engine):

    """
    This function ingests the dataframe
    into the database.
    """

    logging.info(f"Ingesting data into {table_name}...")

    df.to_sql(
        name=table_name,
        con=engine,
        if_exists='replace',
        index=False
    )

    logging.info(f"Data successfully ingested into {table_name}.")


# --------------------------------------------------
# 6. Main Execution
# --------------------------------------------------

if __name__ == '__main__':

    try:

        # Database connection
        engine = create_engine(
            "mysql+mysqlconnector://root:YOUR_PASSWORD@localhost:3306/inventory_db"
        )

        with engine.connect() as conn:

            logging.info("Database connection successful.")

            # Create vendor summary
            summary_df = create_vendor_summary(conn)

            logging.info("Vendor summary preview:")
            logging.info("\n%s", summary_df.head())

            print("Vendor Summary:")
            print(summary_df.head())

            # Clean data
            clean_df = clean_data(summary_df)

            print("\nCleaned Vendor Summary:")
            print(clean_df.head())

            # Ingest data
            ingest_db(
                clean_df,
                'vendor_sales_summary',
                engine
            )

            print("\nVendor Summary Table Created Successfully!")

            logging.info("Vendor summary process completed.")

    except Exception as e:

        logging.exception("Vendor summary process failed.")

        print("Error:", e)

    finally:

        if 'engine' in locals():
            engine.dispose()
