def retrieve_beliefs(store, requests):
    return {entity_id: store.get(entity_id, fields) for entity_id, fields in requests.items()}
