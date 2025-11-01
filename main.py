"""
Main CLI interface for URL Validation & TLD Correction System.
"""

import asyncio
import sys
import argparse
from pathlib import Path
from datetime import datetime

from loguru import logger
from tqdm import tqdm

from src.core.coordinator import URLValidationCoordinator
from src.config.settings import Settings
from src.utils.url_parser import URLParser


def setup_logging(config: Settings):
    """
    Setup logging configuration.

    Args:
        config: Application settings
    """
    # Ensure log directory exists
    import os
    log_file = getattr(config, 'LOG_FILE', 'logs/validation.log')
    log_dir = os.path.dirname(log_file)
    os.makedirs(log_dir, exist_ok=True)

    # Remove default handler
    logger.remove()

    # Add file handler
    logger.add(
        log_file,
        rotation="100 MB",
        retention="30 days",
        level=config.LOG_LEVEL,
        format="{time:YYYY-MM-DD HH:mm:ss} | {level} | {name}:{function}:{line} | {message}"
    )

    # Add console handler
    logger.add(
        sys.stdout,
        level=config.LOG_LEVEL,
        format="<green>{time:HH:mm:ss}</green> | <level>{level}</level> | <cyan>{message}</cyan>",
        colorize=True
    )


def parse_arguments():
    """
    Parse command line arguments.

    Returns:
        Parsed arguments
    """
    parser = argparse.ArgumentParser(
        description="URL Validation & TLD Correction System",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py data/input/urls_to_validate.csv
  python main.py data/input/urls_to_validate.csv --batch-size 50
  python main.py data/input/urls_to_validate.csv --validate-config
  python main.py --single-url "example.com" --business-name "Example Corp"
        """
    )

    parser.add_argument(
        'input_file',
        nargs='?',
        help='Path to input CSV file containing URLs to validate'
    )

    parser.add_argument(
        '--single-url',
        help='Validate a single URL (requires --business-name)'
    )

    parser.add_argument(
        '--business-name',
        help='Business name for single URL validation'
    )

    parser.add_argument(
        '--category',
        default='',
        help='Business category for single URL validation'
    )

    parser.add_argument(
        '--batch-size',
        type=int,
        help='Processing batch size (default: from config)'
    )

    parser.add_argument(
        '--validate-config',
        action='store_true',
        help='Validate configuration and exit'
    )

    parser.add_argument(
        '--config-file',
        help='Path to custom configuration file'
    )

    parser.add_argument(
        '--output-dir',
        help='Output directory (default: from config)'
    )

    parser.add_argument(
        '--verbose', '-v',
        action='store_true',
        help='Enable verbose logging'
    )

    parser.add_argument(
        '--quiet', '-q',
        action='store_true',
        help='Suppress progress bars and non-error output'
    )

    return parser.parse_args()


async def validate_single_url(args, config: Settings):
    """
    Validate a single URL.

    Args:
        args: Command line arguments
        config: Application configuration
    """
    if not args.single_url:
        logger.error("Single URL validation requires --single-url parameter")
        return

    if not args.business_name:
        logger.warning("Business name not provided, using URL domain as fallback")

    coordinator = URLValidationCoordinator(config)

    try:
        logger.info(f"Validating single URL: {args.single_url}")

        result = await coordinator.validate_single_url(
            args.single_url,
            args.business_name or "",
            args.category
        )

        # Display result
        print("\n" + "="*60)
        print("VALIDATION RESULT")
        print("="*60)

        status = result.get('final_status', 'unknown')
        if status == 'valid':
            print(f"✅ URL is VALID: {result.get('final_url', 'N/A')}")
            print(f"   Method: {result.get('validation_method', 'N/A')}")
        elif status == 'corrected':
            print(f"🔧 URL CORRECTED: {result.get('final_url', 'N/A')}")
            print(f"   Original: {result.get('original_url', 'N/A')}")
            print(f"   Method: {result.get('validation_method', 'N/A')}")
        else:
            print(f"❌ URL FAILED: {result.get('original_url', 'N/A')}")
            print(f"   Reason: {result.get('failure_reason', 'Unknown')}")
            print(f"   Stage: {result.get('validation_stage', 'N/A')}")

        if result.get('confidence_score'):
            print(".1%")

        print("="*60)

    except Exception as e:
        logger.error(f"Single URL validation failed: {e}")
        sys.exit(1)

    finally:
        await coordinator.cleanup()


async def validate_batch_urls(args, config: Settings):
    """
    Validate URLs from input file.

    Args:
        args: Command line arguments
        config: Application configuration
    """
    if not args.input_file:
        logger.error("Batch validation requires input file path")
        return

    input_path = Path(args.input_file)
    if not input_path.exists():
        logger.error(f"Input file not found: {input_path}")
        sys.exit(1)

    # Update config with command line options
    if args.output_dir:
        config.OUTPUT_DIR = args.output_dir

    coordinator = URLValidationCoordinator(config)

    try:
        start_time = datetime.now()
        logger.info(f"Starting batch validation of URLs from: {input_path}")

        # Validate URLs
        results = await coordinator.validate_urls_with_retry(
            str(input_path),
            batch_size=args.batch_size
        )

        end_time = datetime.now()
        duration = (end_time - start_time).total_seconds()

        # Display summary
        if not args.quiet:
            print("\n" + "="*60)
            print("BATCH VALIDATION COMPLETED")
            print("="*60)
            print(f"Input file: {input_path}")
            print(f"Total URLs processed: {results['stats']['total_urls']}")
            print(f"Valid URLs: {results['summary']['valid_urls']}")
            print(f"Corrected URLs: {results['summary']['corrected_urls']}")
            print(f"Failed URLs: {results['summary']['failed_urls']}")
            print(".1%")
            print(".1%")
            print(f"Total time: {duration:.1f} seconds")
            print(".1f")
            print("\nOutput files:")

            for file_type, file_path in results['export_files'].items():
                print(f"  {file_type.upper()}: {file_path}")

            if results['errors']:
                print(f"\nErrors encountered: {len(results['errors'])}")
                for error in results['errors'][:3]:  # Show first 3 errors
                    print(f"  - {error}")

            print("="*60)

        # Log detailed statistics
        logger.info(f"Batch validation completed in {duration:.1f}s")
        logger.info(f"Results: {results['summary']['valid_urls']} valid, "
                   f"{results['summary']['corrected_urls']} corrected, "
                   f"{results['summary']['failed_urls']} failed")

    except Exception as e:
        logger.error(f"Batch validation failed: {e}")
        sys.exit(1)

    finally:
        await coordinator.cleanup()


def validate_config_and_exit(config: Settings):
    """
    Validate configuration and display results.

    Args:
        config: Application configuration
    """
    print("✅ Configuration loaded successfully")

    # Display current settings
    print("\nCurrent Configuration:")
    print("-" * 40)

    print(f"DNS Concurrent Limit: {config.DNS_CONCURRENT}")
    print(f"WHOIS QPS Limit: {config.WHOIS_QPS}")
    print(f"HTTP Concurrent Limit: {config.HTTP_CONCURRENT}")
    print(f"Search QPM Limit: {config.SEARCH_QPM}")

    print(f"DNS Timeout: {config.DNS_TIMEOUT}s")
    print(f"WHOIS Timeout: {config.WHOIS_TIMEOUT}s")
    print(f"HTTP Timeout: {config.HTTP_TIMEOUT}s")
    print(f"Search Timeout: {config.SEARCH_TIMEOUT}s")

    print(f"Output Directory: {config.OUTPUT_DIR}")
    print(f"Log Level: {config.LOG_LEVEL}")

    print(f"\nEnabled Validators:")
    print(f"  DNS: {'✅' if config.ENABLE_DNS_VALIDATION else '❌'}")
    print(f"  HTTP: {'✅' if config.ENABLE_HTTP_VALIDATION else '❌'}")
    print(f"  WHOIS: {'✅' if config.ENABLE_WHOIS_VALIDATION else '❌'}")
    print(f"  Search: {'✅' if config.ENABLE_SEARCH_VALIDATION else '❌'}")

    print(f"\nSuccess Rate Optimizations:")
    print(f"  Smart TLD Prioritization: {'✅' if config.ENABLE_SMART_TLD_PRIORITIZATION else '❌'}")
    print(f"  Regional DNS: {'✅' if config.ENABLE_REGIONAL_DNS else '❌'}")
    print(f"  Adaptive Timeouts: {'✅' if config.ENABLE_ADAPTIVE_TIMEOUTS else '❌'}")
    print(f"  Dynamic Learning: {'✅' if config.ENABLE_DYNAMIC_LEARNING else '❌'}")
    print(f"  Confidence Scoring: {'✅' if config.ENABLE_CONFIDENCE_SCORING else '❌'}")
    print(f"  WHOIS Rotation: {'✅' if config.ENABLE_WHOIS_ROTATION else '❌'}")


async def main():
    """
    Main application entry point.
    """
    args = parse_arguments()

    # Load configuration
    try:
        config = Settings()
    except Exception as e:
        print(f"❌ Failed to load configuration: {e}")
        sys.exit(1)

    # Override log level if verbose
    if args.verbose:
        config.LOG_LEVEL = "DEBUG"

    # Setup logging
    setup_logging(config)

    try:
        if args.validate_config:
            # Just validate config and exit
            validate_config_and_exit(config)

        elif args.single_url:
            # Single URL validation
            await validate_single_url(args, config)

        elif args.input_file:
            # Batch URL validation
            await validate_batch_urls(args, config)

        else:
            # No valid arguments provided
            print("Error: Must provide either input file or --single-url with --business-name")
            print("Use --help for usage information")
            sys.exit(1)

    except KeyboardInterrupt:
        logger.info("Operation cancelled by user")
        sys.exit(1)
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    # Handle Windows event loop policy
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

    asyncio.run(main())
