#!/usr/bin/env python3
"""
Test the user directory configuration.

This script verifies that the test user's directory configuration is working correctly.
"""

import sys
from pathlib import Path

# Add the src directory to Python path so we can import mind_swarm modules
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from mind_swarm.auth import AuthService
from mind_swarm.utils.user_directories import (
    get_user_base_directory,
    get_user_subspaces_directory,
    ensure_user_workspace,
)


def test_user_directories():
    """Test the user directory configuration."""
    auth_service = AuthService()
    
    # Find the test user
    test_user = auth_service.user_storage.get_user_by_username("test@example.com")
    
    if not test_user:
        print("❌ Test user not found!")
        return False
    
    print(f"📋 Testing directories for user: {test_user.username}")
    print(f"🔧 User settings: {test_user.settings}")
    
    # Test base directory calculation
    base_dir = get_user_base_directory(test_user)
    print(f"📁 Base directory: {base_dir}")
    
    # Test subspaces directory calculation
    subspaces_dir = get_user_subspaces_directory(test_user)
    print(f"📂 Subspaces directory: {subspaces_dir}")
    
    # Ensure workspace exists
    ensure_user_workspace(test_user)
    print(f"✅ Workspace ensured")
    
    # Check if directories were created
    if base_dir.exists():
        print(f"✅ Base directory exists: {base_dir}")
    else:
        print(f"❌ Base directory does not exist: {base_dir}")
    
    if subspaces_dir.exists():
        print(f"✅ Subspaces directory exists: {subspaces_dir}")
    else:
        print(f"❌ Subspaces directory does not exist: {subspaces_dir}")
    
    # List contents
    if base_dir.exists():
        contents = list(base_dir.iterdir())
        print(f"📋 Base directory contents: {[p.name for p in contents]}")
    
    return True


if __name__ == "__main__":
    test_user_directories()