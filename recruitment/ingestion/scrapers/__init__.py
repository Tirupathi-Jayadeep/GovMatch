from recruitment.ingestion.scrapers.ssc import SSCScraper
from recruitment.ingestion.scrapers.rrb import RRBScraper
from recruitment.ingestion.scrapers.ibps import IBPSScraper
from recruitment.ingestion.scrapers.tnpsc import TNPSCScraper

from recruitment.ingestion.scrapers.apcrda import APCRDAScraper
from recruitment.ingestion.scrapers.districts import DISTRICT_SCRAPERS
from recruitment.ingestion.scrapers.core import FEEDS

SCRAPERS = {
    item.source_code: item
    for item in (SSCScraper, RRBScraper, IBPSScraper, TNPSCScraper, APCRDAScraper,
                 *DISTRICT_SCRAPERS, *FEEDS)
}
