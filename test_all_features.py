#!/usr/bin/env python3
"""
Comprehensive test script for QPG application
Tests all major features and models
"""

import os
import sys
import time
import requests
import json
import logging
from datetime import datetime

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger("QPG_Test")

class QPGTester:
    def __init__(self, base_url="http://127.0.0.1:8080"):
        self.base_url = base_url
        self.test_results = {}
        
    def test_server_connection(self):
        """Test if the server is running and accessible"""
        try:
            response = requests.get(f"{self.base_url}/", timeout=10)
            if response.status_code == 200:
                logger.info("✓ Server connection successful")
                return True
            else:
                logger.error(f"✗ Server returned status code: {response.status_code}")
                return False
        except Exception as e:
            logger.error(f"✗ Server connection failed: {e}")
            return False
    
    def test_static_files(self):
        """Test if static files are served correctly"""
        try:
            response = requests.get(f"{self.base_url}/static/style.css", timeout=10)
            if response.status_code == 200:
                logger.info("✓ Static files served correctly")
                return True
            else:
                logger.error(f"✗ Static files failed: {response.status_code}")
                return False
        except Exception as e:
            logger.error(f"✗ Static files test failed: {e}")
            return False
    
    def test_routes(self):
        """Test all main routes"""
        routes = [
            "/",
            "/chat", 
            "/generate_questions",
            "/generate_paper",
            "/upload_question_bank"
        ]
        
        all_passed = True
        for route in routes:
            try:
                response = requests.get(f"{self.base_url}{route}", timeout=10)
                if response.status_code == 200:
                    logger.info(f"✓ Route {route} accessible")
                else:
                    logger.error(f"✗ Route {route} failed: {response.status_code}")
                    all_passed = False
            except Exception as e:
                logger.error(f"✗ Route {route} test failed: {e}")
                all_passed = False
        
        return all_passed
    
    def test_chat_api(self):
        """Test the chat API functionality"""
        try:
            chat_data = {
                "message": "Hello, can you help me with a simple math question?",
                "conversation_history": []
            }
            
            response = requests.post(
                f"{self.base_url}/api/chat",
                json=chat_data,
                timeout=30
            )
            
            if response.status_code == 200:
                result = response.json()
                if result.get("status") == "success" and result.get("response"):
                    logger.info("✓ Chat API working correctly")
                    return True
                else:
                    logger.error(f"✗ Chat API returned invalid response: {result}")
                    return False
            else:
                logger.error(f"✗ Chat API failed: {response.status_code}")
                return False
        except Exception as e:
            logger.error(f"✗ Chat API test failed: {e}")
            return False
    
    def test_question_bank_generation(self):
        """Test question bank generation"""
        try:
            # Prepare test data
            form_data = {
                'grade': '6',
                'subject': 'Mathematics',
                'topic': 'Fractions',
                'board': 'CBSE',
                'question_types[]': ['MCQ', 'Short Answer'],
                'marks_for_type[MCQ]': '1',
                'count_for_type[MCQ]': '2',
                'marks_for_type[Short Answer]': '2',
                'count_for_type[Short Answer]': '2',
                'blooms_levels': ['Remember', 'Understand'],
                'export_format': 'excel',
                'custom_prompt': 'Focus on basic fraction operations'
            }
            
            response = requests.post(
                f"{self.base_url}/generate_questions",
                data=form_data,
                timeout=60
            )
            
            if response.status_code == 200:
                if "Question Bank generated successfully!" in response.text:
                    logger.info("✓ Question bank generation working")
                    return True
                else:
                    logger.error("✗ Question bank generation failed - no success message")
                    return False
            else:
                logger.error(f"✗ Question bank generation failed: {response.status_code}")
                return False
        except Exception as e:
            logger.error(f"✗ Question bank generation test failed: {e}")
            return False
    
    def test_question_paper_generation(self):
        """Test question paper generation"""
        try:
            # Prepare test data
            form_data = {
                'grade': '7',
                'subject': 'Science',
                'total_marks': '50',
                'num_questions': '10',
                'easy_questions': '4',
                'medium_questions': '4',
                'hard_questions': '2',
                'board': 'CBSE',
                'blooms_levels': ['Remember', 'Understand', 'Apply'],
                'custom_instructions': 'Focus on basic science concepts',
                'paper_template': 'default',
                'include_images': 'on'
            }
            
            response = requests.post(
                f"{self.base_url}/generate_paper",
                data=form_data,
                timeout=120
            )
            
            if response.status_code == 200:
                # Check if we got a preview page or success
                if "preview" in response.text.lower() or "question paper" in response.text.lower():
                    logger.info("✓ Question paper generation working")
                    return True
                else:
                    logger.error("✗ Question paper generation failed - no preview generated")
                    return False
            else:
                logger.error(f"✗ Question paper generation failed: {response.status_code}")
                return False
        except Exception as e:
            logger.error(f"✗ Question paper generation test failed: {e}")
            return False
    
    def test_models_import(self):
        """Test if all models can be imported correctly"""
        try:
            # Test model imports
            from qg_model import generate_question_bank
            from qp_model import generate_question_paper
            from qbp_model import populate_question_bank
            
            logger.info("✓ All models imported successfully")
            return True
        except Exception as e:
            logger.error(f"✗ Model import failed: {e}")
            return False
    
    def run_all_tests(self):
        """Run all tests and return summary"""
        logger.info("Starting comprehensive QPG testing...")
        logger.info("=" * 50)
        
        tests = [
            ("Server Connection", self.test_server_connection),
            ("Static Files", self.test_static_files),
            ("Routes", self.test_routes),
            ("Model Imports", self.test_models_import),
            ("Chat API", self.test_chat_api),
            ("Question Bank Generation", self.test_question_bank_generation),
            ("Question Paper Generation", self.test_question_paper_generation),
        ]
        
        results = {}
        passed = 0
        total = len(tests)
        
        for test_name, test_func in tests:
            logger.info(f"\nTesting: {test_name}")
            try:
                result = test_func()
                results[test_name] = result
                if result:
                    passed += 1
            except Exception as e:
                logger.error(f"Test {test_name} crashed: {e}")
                results[test_name] = False
        
        # Print summary
        logger.info("\n" + "=" * 50)
        logger.info("TEST SUMMARY")
        logger.info("=" * 50)
        
        for test_name, result in results.items():
            status = "PASS" if result else "FAIL"
            logger.info(f"{test_name}: {status}")
        
        logger.info(f"\nOverall: {passed}/{total} tests passed")
        
        if passed == total:
            logger.info("🎉 All tests passed! QPG is ready for distribution.")
            return True
        else:
            logger.error(f"❌ {total - passed} tests failed. Please fix issues before distribution.")
            return False

def main():
    """Main test function"""
    print("QPG Comprehensive Test Suite")
    print("=" * 40)
    
    # Check if server is running
    tester = QPGTester()
    
    if not tester.test_server_connection():
        print("\n❌ Server is not running!")
        print("Please start the server first:")
        print("  python app.py --browser")
        print("  or")
        print("  python serve.py")
        return False
    
    # Run all tests
    success = tester.run_all_tests()
    
    if success:
        print("\n✅ QPG is ready for distribution!")
    else:
        print("\n❌ Please fix the failing tests before distribution.")
    
    return success

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)