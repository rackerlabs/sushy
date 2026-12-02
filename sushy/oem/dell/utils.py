# Licensed under the Apache License, Version 2.0 (the "License"); you may
# not use this file except in compliance with the License. You may obtain
# a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS, WITHOUT
# WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied. See the
# License for the specific language governing permissions and limitations
# under the License.

import logging
import time
from typing import Any

import sushy
from sushy import exceptions
from sushy.resources import base

LOG = logging.getLogger(__name__)


def action_target(resource: base.ResourceBase,
                  actions: base.CompositeField | None,
                  field: str, name: str) -> str:
    """Return the target URI of an advertised OEM action.

    :param resource: Resource the action belongs to, used in errors.
    :param actions: The resource's parsed ``Actions`` field, or None when
        the resource advertises no actions at all.
    :param field: Attribute name of the action on ``actions``.
    :param name: Redfish action name, used in errors.
    :returns: The action's target URI.
    :raises: MissingActionError if the action or its target is missing.
    """
    action: Any = getattr(actions, field, None) if actions else None
    target_uri = action.target_uri if action else None
    if not target_uri:
        raise exceptions.MissingActionError(action=name,
                                            resource=resource.path)
    return target_uri


def reboot_system(system):
    if system.power_state != sushy.POWER_STATE_OFF:
        system.reset_system(sushy.RESET_FORCE_OFF)
        LOG.info('Requested system power OFF')

    while system.power_state != sushy.POWER_STATE_OFF:
        time.sleep(30)
        system.refresh()

    LOG.info('System is powered OFF')

    system.reset_system(sushy.RESET_ON)

    LOG.info('Requested system power ON')

    while system.power_state != sushy.POWER_STATE_ON:
        time.sleep(30)
        system.refresh()

    LOG.info('System powered ON')
