import requests
import sys
import json
from datetime import datetime, timezone, timedelta

class StudyPlannerAPITester:
    def __init__(self, base_url="https://studymax-ai.preview.emergentagent.com"):
        self.base_url = base_url
        self.api_url = f"{base_url}/api"
        self.token = None
        self.user_data = None
        self.tests_run = 0
        self.tests_passed = 0
        self.errors = []

    def log_test(self, name, success, message=""):
        """Log test result"""
        self.tests_run += 1
        if success:
            self.tests_passed += 1
            print(f"✅ {name} - PASSED")
        else:
            print(f"❌ {name} - FAILED: {message}")
            self.errors.append(f"{name}: {message}")

    def make_request(self, method, endpoint, data=None, require_auth=False):
        """Make HTTP request with proper headers"""
        url = f"{self.api_url}{endpoint}"
        headers = {'Content-Type': 'application/json'}
        
        if require_auth and self.token:
            headers['Authorization'] = f'Bearer {self.token}'
        
        try:
            if method == 'GET':
                response = requests.get(url, headers=headers, params=data)
            elif method == 'POST':
                response = requests.post(url, json=data, headers=headers)
            elif method == 'PUT':
                response = requests.put(url, json=data, headers=headers)
            elif method == 'DELETE':
                response = requests.delete(url, headers=headers)
            
            return response
        except Exception as e:
            print(f"Request error: {str(e)}")
            return None

    def test_signup(self):
        """Test user signup"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        signup_data = {
            "name": f"Test User {timestamp}",
            "email": f"testuser_{timestamp}@example.com",
            "password": "testpass123"
        }
        
        response = self.make_request('POST', '/auth/signup', signup_data)
        
        if response and response.status_code == 200:
            data = response.json()
            if 'token' in data and 'user' in data:
                self.token = data['token']
                self.user_data = data['user']
                self.log_test("User Signup", True)
                return True
            else:
                self.log_test("User Signup", False, "Missing token or user in response")
        else:
            error_msg = response.json().get('detail', 'Unknown error') if response else 'Connection error'
            self.log_test("User Signup", False, f"Status: {response.status_code if response else 'N/A'}, Error: {error_msg}")
        
        return False

    def test_login(self):
        """Test user login"""
        if not self.user_data:
            self.log_test("User Login", False, "No user data available for login")
            return False
            
        # Extract email from user_data
        login_data = {
            "email": self.user_data.get('email'),
            "password": "testpass123"
        }
        
        response = self.make_request('POST', '/auth/login', login_data)
        
        if response and response.status_code == 200:
            data = response.json()
            if 'token' in data:
                self.token = data['token']
                self.log_test("User Login", True)
                return True
            else:
                self.log_test("User Login", False, "Missing token in response")
        else:
            error_msg = response.json().get('detail', 'Unknown error') if response else 'Connection error'
            self.log_test("User Login", False, f"Status: {response.status_code if response else 'N/A'}, Error: {error_msg}")
        
        return False

    def test_user_profile(self):
        """Test user profile operations"""
        # Get current user
        response = self.make_request('GET', '/user/me', require_auth=True)
        if response and response.status_code == 200:
            self.log_test("Get User Profile", True)
        else:
            error_msg = response.json().get('detail', 'Unknown error') if response else 'Connection error'
            self.log_test("Get User Profile", False, f"Status: {response.status_code if response else 'N/A'}, Error: {error_msg}")
            return False
        
        # Update user profile
        update_data = {
            "college": "MIT",
            "year": "3rd Year",
            "weekday_hours": 4,
            "weekend_hours": 6
        }
        
        response = self.make_request('PUT', '/user/me', update_data, require_auth=True)
        if response and response.status_code == 200:
            self.log_test("Update User Profile", True)
            return True
        else:
            error_msg = response.json().get('detail', 'Unknown error') if response else 'Connection error'
            self.log_test("Update User Profile", False, f"Status: {response.status_code if response else 'N/A'}, Error: {error_msg}")
            return False

    def test_subjects_crud(self):
        """Test subjects CRUD operations"""
        # Create subject
        subject_data = {
            "name": "Data Structures",
            "credits": 4,
            "confidence": 3,
            "strong_areas": ["Arrays", "Linked Lists"],
            "weak_areas": ["Trees", "Graphs"]
        }
        
        response = self.make_request('POST', '/subjects', subject_data, require_auth=True)
        if response and response.status_code == 200:
            subject = response.json()
            subject_id = subject['id']
            self.log_test("Create Subject", True)
        else:
            error_msg = response.json().get('detail', 'Unknown error') if response else 'Connection error'
            self.log_test("Create Subject", False, f"Status: {response.status_code if response else 'N/A'}, Error: {error_msg}")
            return False
        
        # Get all subjects
        response = self.make_request('GET', '/subjects', require_auth=True)
        if response and response.status_code == 200:
            subjects = response.json()
            if len(subjects) > 0:
                self.log_test("Get All Subjects", True)
            else:
                self.log_test("Get All Subjects", False, "No subjects returned")
        else:
            error_msg = response.json().get('detail', 'Unknown error') if response else 'Connection error'
            self.log_test("Get All Subjects", False, f"Status: {response.status_code if response else 'N/A'}, Error: {error_msg}")
        
        # Get specific subject
        response = self.make_request('GET', f'/subjects/{subject_id}', require_auth=True)
        if response and response.status_code == 200:
            self.log_test("Get Specific Subject", True)
        else:
            error_msg = response.json().get('detail', 'Unknown error') if response else 'Connection error'
            self.log_test("Get Specific Subject", False, f"Status: {response.status_code if response else 'N/A'}, Error: {error_msg}")
        
        # Update subject
        update_data = {"confidence": 4}
        response = self.make_request('PUT', f'/subjects/{subject_id}', update_data, require_auth=True)
        if response and response.status_code == 200:
            self.log_test("Update Subject", True)
        else:
            error_msg = response.json().get('detail', 'Unknown error') if response else 'Connection error'
            self.log_test("Update Subject", False, f"Status: {response.status_code if response else 'N/A'}, Error: {error_msg}")
        
        # Store subject_id for later tests
        self.subject_id = subject_id
        return True

    def test_tasks_crud(self):
        """Test tasks CRUD operations"""
        if not hasattr(self, 'subject_id'):
            self.log_test("Create Task", False, "No subject_id available")
            return False
            
        # Create task
        task_data = {
            "subject_id": self.subject_id,
            "subject_name": "Data Structures",
            "title": "Study Binary Trees",
            "description": "Learn about tree traversal algorithms",
            "date": datetime.now().strftime("%Y-%m-%d"),
            "duration": 60,
            "cognitive_load": "High"
        }
        
        response = self.make_request('POST', '/tasks', task_data, require_auth=True)
        if response and response.status_code == 200:
            task = response.json()
            task_id = task['id']
            self.log_test("Create Task", True)
        else:
            error_msg = response.json().get('detail', 'Unknown error') if response else 'Connection error'
            self.log_test("Create Task", False, f"Status: {response.status_code if response else 'N/A'}, Error: {error_msg}")
            return False
        
        # Get all tasks
        response = self.make_request('GET', '/tasks', require_auth=True)
        if response and response.status_code == 200:
            tasks = response.json()
            if len(tasks) > 0:
                self.log_test("Get All Tasks", True)
            else:
                self.log_test("Get All Tasks", False, "No tasks returned")
        else:
            error_msg = response.json().get('detail', 'Unknown error') if response else 'Connection error'
            self.log_test("Get All Tasks", False, f"Status: {response.status_code if response else 'N/A'}, Error: {error_msg}")
        
        # Update task (mark as completed)
        update_data = {"completed": True}
        response = self.make_request('PUT', f'/tasks/{task_id}', update_data, require_auth=True)
        if response and response.status_code == 200:
            self.log_test("Update Task (Complete)", True)
        else:
            error_msg = response.json().get('detail', 'Unknown error') if response else 'Connection error'
            self.log_test("Update Task (Complete)", False, f"Status: {response.status_code if response else 'N/A'}, Error: {error_msg}")
        
        return True

    def test_schedule_generation(self):
        """Test adaptive schedule generation"""
        response = self.make_request('POST', '/schedule/generate', require_auth=True)
        
        if response and response.status_code == 200:
            data = response.json()
            if 'message' in data and 'tasks_created' in data:
                self.log_test("Schedule Generation", True)
                return True
            else:
                self.log_test("Schedule Generation", False, "Invalid response format")
        else:
            error_msg = response.json().get('detail', 'Unknown error') if response else 'Connection error'
            self.log_test("Schedule Generation", False, f"Status: {response.status_code if response else 'N/A'}, Error: {error_msg}")
        
        return False

    def test_ai_advice(self):
        """Test AI advice generation"""
        advice_data = {
            "subjects": [
                {
                    "name": "Data Structures",
                    "confidence": 3,
                    "credits": 4,
                    "weak_areas": ["Trees", "Graphs"],
                    "strong_areas": ["Arrays", "Linked Lists"]
                }
            ],
            "current_progress": "Completed 2/5 tasks today. 1 subjects in total."
        }
        
        response = self.make_request('POST', '/ai/advice', advice_data, require_auth=True)
        
        if response and response.status_code == 200:
            data = response.json()
            if 'advice' in data and data['advice']:
                self.log_test("AI Advice Generation", True)
                print(f"   AI Advice Preview: {data['advice'][:100]}...")
                return True
            else:
                self.log_test("AI Advice Generation", False, "No advice in response")
        else:
            error_msg = response.json().get('detail', 'Unknown error') if response else 'Connection error'
            self.log_test("AI Advice Generation", False, f"Status: {response.status_code if response else 'N/A'}, Error: {error_msg}")
        
        return False

    def run_all_tests(self):
        """Run all backend tests"""
        print(f"\n🚀 Starting AI Study Planner Backend Tests")
        print(f"Base URL: {self.base_url}")
        print("=" * 60)
        
        # Test authentication flow
        if not self.test_signup():
            print("❌ Cannot continue without successful signup")
            return self.get_results()
        
        if not self.test_login():
            print("❌ Cannot continue without successful login")
            return self.get_results()
        
        # Test core functionality
        self.test_user_profile()
        self.test_subjects_crud()
        self.test_tasks_crud()
        self.test_schedule_generation()
        
        # Test AI integration
        print("\n🤖 Testing AI Integration (this may take a few seconds)...")
        self.test_ai_advice()
        
        return self.get_results()

    def get_results(self):
        """Get test results summary"""
        print("\n" + "=" * 60)
        print(f"📊 Test Results Summary")
        print(f"Tests Run: {self.tests_run}")
        print(f"Tests Passed: {self.tests_passed}")
        print(f"Tests Failed: {self.tests_run - self.tests_passed}")
        print(f"Success Rate: {(self.tests_passed/self.tests_run*100):.1f}%" if self.tests_run > 0 else "0%")
        
        if self.errors:
            print(f"\n❌ Failed Tests:")
            for error in self.errors:
                print(f"   - {error}")
        
        return {
            'tests_run': self.tests_run,
            'tests_passed': self.tests_passed,
            'success_rate': (self.tests_passed/self.tests_run*100) if self.tests_run > 0 else 0,
            'errors': self.errors
        }

def main():
    tester = StudyPlannerAPITester()
    results = tester.run_all_tests()
    
    # Exit with error code if tests failed
    if results['success_rate'] < 100:
        sys.exit(1)
    else:
        print("\n🎉 All tests passed!")
        sys.exit(0)

if __name__ == "__main__":
    main()