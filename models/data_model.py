# coding: utf-8
"""
Data model for IoT scenarios
Direct port from Azure implementation
"""

import json


class DataModel(object):
    """
    Data model for scenario messages
    """
    def __init__(self):
        super().__init__()
        self.content = []
        self.deletedID = []

    def set_content(self, data):
        if isinstance(data, list):
            self.content = data

    def set_deleted_id(self, deleted_id):
        if isinstance(deleted_id, list):
            self.deletedID = deleted_id

    def __repr__(self):
        if self.content and self.deletedID:
            return f"Content: {self.content}, Deleted: {self.deletedID}"
        elif self.content:
            return f"Content: {self.content}"
        else:
            return f"Deleted: {self.deletedID}"


def convert_data_model(content_list, deleted_id_list, scenario_type):
    """
    Convert content and deleted IDs to message format
    
    Args:
        content_list: List of scenario content objects
        deleted_id_list: List of deleted scenario IDs
        scenario_type: Either "ScenarioUser" or "ScenarioSquare"
    
    Returns:
        Dictionary with scenario_type as key and DataModel dict as value
    """
    data = {}
    data_model = DataModel()
    
    if deleted_id_list:
        data_model.set_deleted_id(deleted_id_list)
    if content_list:
        data_model.set_content(content_list)
    
    data[scenario_type] = data_model.__dict__
    return data
