"""Operating state for a group, separate from the two durable queues."""
from datetime import timedelta
from google.cloud import firestore
from .repository import now


def mode(group):
    if 'operationMode' in group:
        return group['operationMode']
    config = group.get('groupConfig') or {}
    manual = bool(config.get('prepared'))
    automatic = bool(config.get('enabled'))
    if manual and automatic:
        return 'conflict'
    return 'manual' if manual else 'automated' if automatic else 'stopped'


def has_automation(group):
    config = group.get('groupConfig') or {}
    return bool(config.get('automation_configured') or config.get('enabled') or mode(group)=='automated')


def automation_access(features):
    return bool(features.get('automations') and features.get('scout_automatic'))


def visible_mode(db, tid, did, group, tx=None):
    current = mode(group)
    run = group.get('operationRun')
    if current != 'manual' or not run:
        return current
    command = db.collection('tenants').document(tid).collection('queueCommands').document(run).get(transaction=tx).to_dict()
    if command and command.get('deferred') and command.get('state') in {'queued','selected'}:
        return current
    if command and command.get('state')=='aborted':
        return 'stopped'
    if not command or command.get('state') != 'complete':
        started=group.get('operationStartedAt')
        if not started or started > now()-timedelta(minutes=2):
            return current
    query = db.collection('distributionJobs')
    for field, value in [('tenantId', tid), ('destinationId', did), ('manualReleaseKey', run)]:
        query = query.where(filter=firestore.FieldFilter(field, '==', value))
    query = query.where(filter=firestore.FieldFilter('state', 'in', ['pending', 'running']))
    return current if list(query.limit(1).stream(transaction=tx)) else 'stopped'


def permits(group, job):
    """Legacy single-mode schedules remain usable until explicitly configured."""
    current = mode(group)
    if current == 'conflict':
        return False
    if 'operationMode' not in group:
        if current in {'manual','automated'} and job.get('workflow') in {'manual','automated'}:
            return job['workflow'] == current
        return True
    if current == 'stopped' or job.get('workflow') != current:
        return False
    run = group.get('operationRun')
    return current != 'manual' or not run or job.get('manualReleaseKey') == run
