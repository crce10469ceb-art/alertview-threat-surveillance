import importlib, traceback, sys, unittest

# Import the test module
try:
    test_mod = importlib.import_module('test_backend')
except Exception as e:
    print('Failed to import test_backend:', e)
    sys.exit(1)

# List of test functions to run
functions = [
    getattr(test_mod, 'test_models', None),
    getattr(test_mod, 'test_fusion', None),
    getattr(test_mod, 'test_db_and_routes', None),
]

all_passed = True
for func in functions:
    if func is None:
        print('Missing test function')
        all_passed = False
        continue
    try:
        func()
        print(f"{func.__name__} passed")
    except AssertionError as ae:
        print(f"{func.__name__} FAILED: AssertionError -> {ae}")
        all_passed = False
    except Exception as ex:
        print(f"{func.__name__} FAILED: {type(ex).__name__} -> {ex}")
        traceback.print_exc()
        all_passed = False

stage2_suite = unittest.defaultTestLoader.loadTestsFromName('test_prediction_stage2')
stage2_result = unittest.TextTestRunner(verbosity=2).run(stage2_suite)
all_passed = all_passed and stage2_result.wasSuccessful()

if all_passed:
    print('ALL TESTS PASSED')
else:
    print('Some tests failed')
    sys.exit(1)
