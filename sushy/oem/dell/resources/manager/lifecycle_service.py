# Copyright (c) 2020-2021 Dell Inc. or its subsidiaries.
#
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

from collections.abc import Iterable
import logging
from typing import Any

from sushy import exceptions
from sushy.oem.dell.resources.manager import constants as mgr_cons
from sushy.oem.dell import utils
from sushy.resources import base
from sushy.resources import common
from sushy.taskmonitor import TaskMonitor

LOG = logging.getLogger(__name__)


def _allowable_values(value: Any) -> list[str] | None:
    """Normalize a ``@Redfish.AllowableValues`` annotation.

    Firmware is expected to advertise a list of strings, but a single
    string is accepted as a one-element list. Any other shape is treated
    as not advertised rather than failing to load the whole resource.
    """
    if isinstance(value, str):
        return [value]
    if isinstance(value, list) and all(isinstance(v, str) for v in value):
        return value
    LOG.warning('Ignoring malformed AllowableValues annotation: %r', value)
    return None


class SupportAssistCollectionActionField(common.ActionField):
    ignore_cert_warning_values = base.Field(
        'IgnoreCertWarning@Redfish.AllowableValues',
        adapter=_allowable_values)


class ActionsField(base.CompositeField):
    remote_service_api_status = common.ActionField(
        "#DellLCService.GetRemoteServicesAPIStatus")
    support_assist_get_eula_status = common.ActionField(
        '#DellLCService.SupportAssistGetEULAStatus')
    support_assist_accept_eula = common.ActionField(
        '#DellLCService.SupportAssistAcceptEULA')
    support_assist_collection = SupportAssistCollectionActionField(
        '#DellLCService.SupportAssistCollection')


class DellLCService(base.ResourceBase):

    _actions = ActionsField('Actions')
    _OK_STATUS_CODE = 200
    _READY_STATUS = 'Ready'
    identity = base.Field('Id', required=True)

    def __init__(self, connector, identity, redfish_version=None,
                 registries=None):
        """A class representing a DellLCService.

        :param connector: A Connector instance
        :param identity: The identity of the DellLCService resource
        :param redfish_version: The version of Redfish. Used to construct
            the object according to schema of the given version.
        :param registries: Dict of Redfish Message Registry objects to be
            used in any resource that needs registries to parse messages.
        """
        super().__init__(
            connector, identity, redfish_version, registries)

    def _is_remote_service_api_status_ready(self, status_field):
        """Checks remote service status field

        :param status_field: Status field to check, e.g., LCStatus, RTStatus
        :returns: True if response returned and status field is Ready,
            otherwise False.
        """
        target_uri = self._actions.remote_service_api_status.target_uri
        response = self._conn.post(target_uri, data={})
        if response.status_code != self._OK_STATUS_CODE:
            return False
        data = response.json()
        return data[status_field] == self._READY_STATUS

    def is_idrac_ready(self):
        """Indicates if the iDRAC is ready to accept commands.

        :returns: A boolean value True/False based on remote service api status
            response.
        """
        LOG.debug('Checking to see if the iDRAC is ready...')
        return self._is_remote_service_api_status_ready('LCStatus')

    def is_realtime_ready(self):
        """Indicates if real-time operations are ready to be accepted.

        :returns: True if ready to accept real-time operations, otherwise
            false.
        """
        LOG.debug('Checking to see if the real-time operations are ready...')
        return self._is_remote_service_api_status_ready('RTStatus')

    def _support_assist_eula_response(self, target):
        response = self._conn.post(target, data={})
        try:
            return response.json() if response.content else {}
        except ValueError as exc:
            raise exceptions.SushyError(
                f'Invalid SupportAssist EULA JSON response: {exc}')

    def support_assist_get_eula_status(self):
        """Return Dell's EULA status, including ExtendedInfo messages.

        Dell identifies accepted/not accepted EULAs with message codes
        SRV074/SRV104 respectively, rather than a boolean property.
        """
        target = utils.action_target(
            self, self._actions, 'support_assist_get_eula_status',
            'SupportAssistGetEULAStatus')
        return self._support_assist_eula_response(target)

    def support_assist_accept_eula(self):
        """Explicitly accept the EULA and return Dell's confirmation."""
        target = utils.action_target(
            self, self._actions, 'support_assist_accept_eula',
            'SupportAssistAcceptEULA')
        return self._support_assist_eula_response(target)

    def support_assist_collect(
            self, *,
            data_types: Iterable[mgr_cons.SupportAssistDataType],
            filter_data: bool,
            share_type: mgr_cons.SupportAssistShareType,
            ip_address: str,
            share_name: str,
            username: str | None = None,
            password: str | None = None,
            port: int | None = None,
            verify_certificate: bool = True) -> TaskMonitor:
        """Start an offline SupportAssist collection to a network share.

        :param data_types: Iterable of SupportAssistDataType enum values.
        :param filter_data: Boolean selecting Dell's PII filtering.
        :param share_type: SupportAssistShareType enum value.
        :param ip_address: Destination hostname or IP address.
        :param share_name: Destination share/directory path.
        :param username: Optional share username.
        :param password: Optional share password.
        :param port: Optional destination port (HTTP/HTTPS).
        :param verify_certificate: Whether to verify the HTTPS destination
            certificate. Must be a bool. Defaults to True; only an explicit
            False disables verification.
        :returns: Standard TaskMonitor, reusable with get_task_monitor(),
            without waiting for completion.
        :raises: MissingActionError if collection is not advertised.
        :raises: InvalidParameterValueError if verify_certificate is not a
            bool, or if advertised firmware values do not support the
            requested HTTPS verification setting.
        :raises: MissingHeaderError if the response has no Location header;
            the collection may nevertheless have been started.
        """
        if not isinstance(verify_certificate, bool):
            raise exceptions.InvalidParameterValueError(
                parameter='verify_certificate', value=verify_certificate,
                valid_values=[True, False])
        target = utils.action_target(
            self, self._actions, 'support_assist_collection',
            'SupportAssistCollection')
        payload: dict[str, Any] = {
            'DataSelectorArrayIn': [item.value for item in data_types],
            'Filter': 'Yes' if filter_data else 'No',
            'ShareType': share_type.value,
            'IPAddress': ip_address,
            'ShareName': share_name,
            'Transmit': 'No',
        }
        if share_type == mgr_cons.SupportAssistShareType.HTTPS:
            ignore_cert_warning = 'Off' if verify_certificate else 'On'
            # Fields are declared as class-level Field objects, so the
            # parsed value is not visible to the type checker.
            action: Any = self._actions.support_assist_collection
            allowed_values: list[str] | None = (
                action.ignore_cert_warning_values)
            if (allowed_values is not None
                    and ignore_cert_warning not in allowed_values):
                raise exceptions.InvalidParameterValueError(
                    parameter='IgnoreCertWarning', value=ignore_cert_warning,
                    valid_values=allowed_values)
            payload['IgnoreCertWarning'] = ignore_cert_warning
        for key, value in (('UserName', username), ('Password', password),
                           ('PortNumber', port)):
            if value is not None:
                payload[key] = value
        response = self._conn.post(target, data=payload)
        monitor_uri = response.headers.get('Location')
        if not monitor_uri:
            # The collection may already be running; say so, so callers
            # do not blindly retry and start a second one.
            raise exceptions.MissingHeaderError(
                message=(f'Response to {target} did not contain a Location '
                         'header. The SupportAssist collection may have '
                         'been started; check the iDRAC jobs before '
                         'retrying.'))
        return TaskMonitor(
            self._conn, monitor_uri, response=response,
            redfish_version=self.redfish_version,
            registries=self.registries)
