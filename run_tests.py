#!/usr/bin/env python3
"""
Test runner for the URL Validation & TLD Correction System.
"""

import sys
import os
import subprocess
import argparse
from pathlib import Path


def run_pytest(args=None):
    """Run tests using pytest."""
    cmd = [sys.executable, "-m", "pytest"]

    if args:
        cmd.extend(args)

    # Add test directory to Python path
    env = os.environ.copy()
    test_dir = Path(__file__).parent / "tests"
    if str(test_dir) not in sys.path:
        env['PYTHONPATH'] = str(test_dir) + os.pathsep + env.get('PYTHONPATH', '')

    print(f"Running: {' '.join(cmd)}")
    result = subprocess.run(cmd, env=env, cwd=Path(__file__).parent)

    return result.returncode == 0


def run_basic_syntax_check():
    """Run basic syntax check on all Python files."""
    print("Running syntax checks...")

    python_files = [
        'main.py',
        'src/config/settings.py',
        'src/core/coordinator.py',
        'src/core/rate_limiter.py',
        'src/core/result_manager.py',
        'src/utils/url_parser.py',
        'src/utils/tld_generator.py',
        'src/validators/dns_validator.py',
        'src/validators/http_validator.py',
        'src/validators/whois_validator.py',
        'src/validators/search_validator.py',
    ]

    success = True
    for file_path in python_files:
        if os.path.exists(file_path):
            try:
                compile(open(file_path).read(), file_path, 'exec')
                print(f"✓ {file_path}")
            except SyntaxError as e:
                print(f"✗ {file_path}: {e}")
                success = False
        else:
            print(f"? {file_path}: FILE NOT FOUND")
            success = False

    return success


def run_import_tests():
    """Test that all modules can be imported."""
    print("Testing module imports...")

    modules_to_test = [
        ('src.config.settings', 'Settings'),
        ('src.utils.url_parser', 'URLParser'),
        ('src.utils.tld_generator', 'TLDGenerator'),
        ('src.core.rate_limiter', 'AdaptiveRateLimiter'),
        ('src.core.result_manager', 'ResultManager'),
        ('src.core.coordinator', 'URLValidationCoordinator'),
        ('src.validators.dns_validator', 'DNSValidator'),
        ('src.validators.http_validator', 'HTTPValidator'),
        ('src.validators.whois_validator', 'WHOISValidator'),
        ('src.validators.search_validator', 'SearchValidator'),
    ]

    success = True
    for module_name, class_name in modules_to_test:
        try:
            module = __import__(module_name, fromlist=[class_name])
            getattr(module, class_name)
            print(f"✓ {module_name}.{class_name}")
        except ImportError as e:
            print(f"✗ {module_name}.{class_name}: {e}")
            success = False
        except AttributeError as e:
            print(f"✗ {module_name}.{class_name}: {e}")
            success = False

    return success


def main():
    """Main test runner function."""
    parser = argparse.ArgumentParser(description="Test runner for URL Validation System")
    parser.add_argument('--syntax-only', action='store_true', help='Run only syntax checks')
    parser.add_argument('--imports-only', action='store_true', help='Run only import tests')
    parser.add_argument('--no-cov', action='store_true', help='Skip coverage reporting')
    parser.add_argument('--verbose', '-v', action='store_true', help='Verbose output')
    parser.add_argument('pytest_args', nargs='*', help='Additional arguments for pytest')

    args = parser.parse_args()

    # Change to project directory
    project_dir = Path(__file__).parent
    os.chdir(project_dir)

    print("=" * 60)
    print("URL Validation & TLD Correction System - Test Suite")
    print("=" * 60)

    # Run syntax checks
    if not args.imports_only:
        syntax_ok = run_basic_syntax_check()
        if not syntax_ok:
            print("\n❌ Syntax errors found!")
            return 1
        print()

    # Run import tests
    if not args.syntax_only:
        imports_ok = run_import_tests()
        if not imports_ok:
            print("\n❌ Import errors found!")
            return 1
        print()

    if args.syntax_only:
        print("✅ Syntax checks completed successfully!")
        return 0

    if args.imports_only:
        print("✅ Import tests completed successfully!")
        return 0

    # Prepare pytest arguments
    pytest_args = []

    if not args.no_cov:
        pytest_args.extend(['--cov=src', '--cov-report=term-missing', '--cov-report=html'])

    if args.verbose:
        pytest_args.append('-v')

    pytest_args.extend(['tests/'])
    pytest_args.extend(args.pytest_args)

    # Run pytest
    print("Running pytest tests...")
    test_success = run_pytest(pytest_args)

    if test_success:
        print("\n✅ All tests passed!")
        return 0
    else:
        print("\n❌ Some tests failed!")
        return 1


if __name__ == "__main__":
    sys.exit(main())



