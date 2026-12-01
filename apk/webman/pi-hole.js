/* Copyright (c) 2026 Cappysan. All rights reserved. */

Ext.define('AS.ARC.apps.pihole.core', {
    extend: 'Ext.util.Observable',

    apiUrl: AS.ARC.util.getUserAppsPath() + 'cappysan-pi-hole/' + 'pi-hole.cgi',

    constructor: function (config) {
        Ext.apply(this, config);
        this.callParent();
        this.init(config);
    },

    init: function () {
        var fn = this;

        fn.win = fn.desktop.createWindow({
            app:       fn.app,
            id:        fn.id,
            itemId:    fn.id,
            title:     '<div class="as-header" style="background-image:url(' + AS.ARC.util.fixDc('/apps/cappysan-pi-hole/images/icon-app-task.png') + ');background-position:50%;background-repeat:no-repeat;"></div><div class="as-header-text">Pi-Hole</div>',

            width:     700,
            height:    500,
            minWidth:  700,
            minHeight: 500,
            resizable: true,
            border:    false,
            layout:    'fit',
            items:     [fn.getMainPanel()],
            listeners: {
                afterrender: function (win) {
                    win.header.items.items[1].hide();
                    fn.loadSettings();
                },
                // Unsaved settings: ask before closing
                beforeclose: function (win) {
                    if (fn._closeConfirmed || !fn.win.down('#settingsTz')) { return true; }
                    if (!fn.settingsChanged(fn.settingsValues())) { return true; }
                    fn.confirmLeave(function () { fn._closeConfirmed = true; win.close(); });
                    return false;
                },
                close: function () {
                    fn.stopStatus();
                }
            }
        });
    },

    loadSettings: function () {
        var fn        = this,
            cardPanel = fn.win.down('#cardPanel');

        fn.stopStatus();
        fn.win.el.mask(_S('COMMON', 'LOADING'));

        AS.ARC.ajax({
            url:    AS.ARC.util.getApiUrlWithSid(fn.apiUrl, { act: 'get', tab: 'settings' }),
            method: 'post',
            success: function (json) {
                fn.win.el.unmask();
                cardPanel.removeAll();
                fn.renderSettingsTab(cardPanel, json);
                fn.startStatus();
                if (fn._pendingTip) {
                    var tip = fn._pendingTip;
                    fn._pendingTip = null;
                    Ext.defer(function () { fn.showStatusTip(tip); }, 100);
                }
            },
            failure: function (json) {
                fn.win.el.unmask();
                AS.ARC.util.showMsgWindow({ 5000: _S('COMMON', 'SESSION_TIMEOUT') }, json, fn.win);
            }
        });
    },

    /* ── Settings ───────────────────────────────────────────────────────── */
    renderSettingsTab: function (cardPanel, json) {
        var fn         = this,
            labelWidth = 160;

        fn._settingsJson = json;

        cardPanel.add(Ext.create('Ext.panel.Panel', {
            cls:        'as-page-panel app-cappysan-pi-hole',
            border:     false,
            layout:     'anchor',
            autoScroll: true,
            defaults:   { anchor: '100%' },
            items: [fn.statusBoxConfig(json.uptime), {
                xtype:    'fieldset',
                title:    _S('PIHOLE', 'SECTION_GENERAL'),
                defaults: { anchor: '100%', msgTarget: AS.ARC.config.msgTarget },
                items: [{
                    xtype:      'textfield',
                    fieldLabel: AS.ARC.util.fontToBold(_S('PIHOLE', 'LABEL_TIMEZONE')),
                    labelWidth: labelWidth,
                    itemId:     'settingsTz',
                    anchor:     '100%',
                    emptyText:  'Etc/GMT',
                    value:      json.tz || ''
                }, {
                    xtype:      'textfield',
                    inputType:  'password',
                    fieldLabel: AS.ARC.util.fontToBold(_S('PIHOLE', 'LABEL_PASSWORD')),
                    labelWidth: labelWidth,
                    itemId:     'settingsPassword',
                    anchor:     '100%',
                    value:      '',
                    emptyText:  json.web_password_set ? _S('PIHOLE', 'HINT_PASSWORD_UNCHANGED') : ''
                }, {
                    xtype:      'displayfield',
                    labelWidth: labelWidth,
                    hideLabel:  true,
                    value:      _S('PIHOLE', 'WARN_PASSWORD_PLAINTEXT')
                }]
            }, {
                xtype:    'fieldset',
                title:    _S('PIHOLE', 'SECTION_TLS'),
                defaults: { anchor: '100%', msgTarget: AS.ARC.config.msgTarget },
                items: [{
                    xtype:      'checkbox',
                    fieldLabel: AS.ARC.util.fontToBold(_S('PIHOLE', 'LABEL_TLS_VALIDITY')),
                    labelWidth: labelWidth,
                    itemId:     'settingsTlsValidity',
                    checked:    json.tls_validity === 1 || json.tls_validity === '1'
                }, {
                    xtype:      'displayfield',
                    labelWidth: labelWidth,
                    hideLabel:  true,
                    // ADM notice style
                    cls:        'note-string',
                    value:      _S('PIHOLE', 'DESC_TLS_VALIDITY')
                }]
            }, {
                xtype:    'fieldset',
                title:    _S('PIHOLE', 'SECTION_NETWORK'),
                defaults: { anchor: '100%', msgTarget: AS.ARC.config.msgTarget },
                items: [{
                    xtype:      'textfield',
                    fieldLabel: AS.ARC.util.fontToBold(_S('PIHOLE', 'LABEL_HTTP')),
                    labelWidth: labelWidth,
                    itemId:     'settingsHttp',
                    anchor:     '100%',
                    // Empty: the default address
                    emptyText:  Ext.String.format(_S('PIHOLE', 'HINT_DEFAULT'), fn.DEFAULT_HTTP),
                    value:      json.web_http || ''
                }, {
                    xtype:      'textfield',
                    fieldLabel: AS.ARC.util.fontToBold(_S('PIHOLE', 'LABEL_HTTPS')),
                    labelWidth: labelWidth,
                    itemId:     'settingsHttps',
                    anchor:     '100%',
                    emptyText:  Ext.String.format(_S('PIHOLE', 'HINT_DEFAULT'), fn.DEFAULT_HTTPS),
                    value:      json.web_https || ''
                }, {
                    xtype:      'checkbox',
                    fieldLabel: AS.ARC.util.fontToBold(_S('PIHOLE', 'LABEL_DHCP')),
                    labelWidth: labelWidth,
                    itemId:     'settingsDhcp',
                    // Disabled while the DHCP server of ADM is active
                    disabled:   !!json.host_dhcp,
                    checked:    !json.host_dhcp && fn.storedDhcp(json)
                }, {
                    xtype:      'displayfield',
                    hideLabel:  true,
                    hidden:     !json.host_dhcp,
                    cls:        'warning-string',
                    value:      _S('PIHOLE', 'WARN_ADM_DHCP')
                }]
            }],
            dockedItems: [{
                xtype: 'toolbar',
                dock:  'bottom',
                ui:    'footer',
                items: [
                    { xtype: 'displayfield', itemId: 'statusTip', width: 350, hidden: true, value: '' },
                    { xtype: 'component', flex: 1 },
                    {
                        xtype:   'button',
                        text:    _S('COMMON', 'APPLY'),
                        handler: function () { fn.saveSettingsTab(); }
                    }
                ]
            }]
        }));
    },

    storedDhcp: function (json) {
        return json.dhcp_passthrough === true || json.dhcp_passthrough === 'true';
    },

    DEFAULT_HTTP:  '0.0.0.0:5010',
    DEFAULT_HTTPS: '0.0.0.0:5011',

    settingsValues: function () {
        var fn       = this,
            get      = function (id) { return fn.win.down('#' + id); },
            tz       = get('settingsTz'),
            password = get('settingsPassword'),
            http     = get('settingsHttp'),
            https    = get('settingsHttps'),
            tls      = get('settingsTlsValidity'),
            dhcp     = get('settingsDhcp');
        return {
            tz:               tz       ? (tz.getValue() || 'Etc/GMT') : 'Etc/GMT',
            web_password:     password ? password.getValue() : '',
            web_http:         (http  && Ext.String.trim(http.getValue()))  || fn.DEFAULT_HTTP,
            web_https:        (https && Ext.String.trim(https.getValue())) || fn.DEFAULT_HTTPS,
            tls_validity:     tls      ? (tls.getValue() ? '1' : '0') : '0',
            dhcp_passthrough: dhcp     ? (dhcp.getValue() ? 'true' : 'false') : 'false'
        };
    },

    settingsChanged: function (v) {
        var json = this._settingsJson || {};
        return v.web_password !== '' ||
               v.tz        !== (json.tz || 'Etc/GMT') ||
               v.web_http  !== (json.web_http  || this.DEFAULT_HTTP) ||
               v.web_https !== (json.web_https || this.DEFAULT_HTTPS) ||
               v.tls_validity !== ((json.tls_validity === 1 || json.tls_validity === '1') ? '1' : '0') ||
               v.dhcp_passthrough !== ((!json.host_dhcp && this.storedDhcp(json)) ? 'true' : 'false');
    },

    // Apply saves the settings, then restarts Pi-hole to apply them
    saveSettingsTab: function () {
        var fn     = this,
            values = fn.settingsValues();

        if (!fn.settingsChanged(values)) {
            fn.showStatusTip('unchanged');
            return;
        }

        var failure = function (json) {
            fn.win.el.unmask();
            AS.ARC.util.showMsgWindow({ 5000: _S('COMMON', 'SESSION_TIMEOUT') }, json, fn.win);
        };

        fn.win.el.mask(_S('COMMON', 'APPLYING'));
        AS.ARC.ajax({
            url:    AS.ARC.util.getApiUrlWithSid(fn.apiUrl, { act: 'set', tab: 'settings' }),
            method: 'post',
            params: values,
            success: function () {
                AS.ARC.ajax({
                    url:    AS.ARC.util.getApiUrlWithSid(fn.apiUrl, { act: 'restart' }),
                    method: 'post',
                    success: function () {
                        fn.win.el.unmask();
                        fn.markRestarting();
                        fn._pendingTip = 'applied';
                        fn.loadSettings();
                    },
                    failure: failure
                });
            },
            failure: failure
        });
    },

    /* ── Status tip ─────────────────────────────────────────────────────── */
    // Same field, icons, texts and animation as the ADM applications, cf: AS.ARC.statusTip
    showStatusTip: function (kind) {
        var fn    = this,
            field = (fn.win && !fn.win.isDestroyed) ? fn.win.down('#statusTip') : null,
            icon, text;

        if (!field || !field.el) { return; }
        if (kind === 'unchanged') {
            icon = '<img style="margin-right:8px;" src="resources/images/icons/' + AS.ARC.util.fixDc('alert.png') + '" alt="" >';
            text = '<span>' + _S('COMMON', 'SETTING_NO_CHANGE') + '</span>';
        } else {
            icon = '<img style="margin-right:8px;" src="resources/images/icons/common_16x16/' + AS.ARC.util.fixDc('common-icon_16X16_status_tip_ok.png') + '" alt="" >';
            text = '<span>' + _S('COMMON', 'APPLY_CHANGE') + '</span>';
        }
        if (fn._tipTimer) { clearTimeout(fn._tipTimer); }
        field.hide();
        field.setValue(icon + ' ' + text);
        field.el.fadeIn({ useDisplay: true });
        field.show();
        fn._tipTimer = setTimeout(function () {
            if (field.el && !field.isDestroyed) { field.el.fadeOut({ useDisplay: false }); }
            fn._tipTimer = null;
        }, 5000);
    },

    // Same confirmation as the ADM applications, cf: AS.ARC.fnTabPanel.onDataConfirm
    confirmLeave: function (onYes) {
        var fn = this,
            popup;

        popup = Ext.create('AS.ARC.msgWindow', {
            parentWin: fn.win,
            title:     _S('COMMON', 'CONFIRMATION'),
            width:     400,
            height:    200,
            iconType:  'question',
            asItems:   [{ xtype: 'displayfield', value: _S('COMMON', 'CONFIRM_SETTING_MODIFY') }],
            fbar: [{
                text:    _S('COMMON', 'YES'),
                handler: function () { popup.close(); onYes(); }
            }, {
                text:    _S('COMMON', 'NO'),
                handler: function () { popup.close(); }
            }]
        });
        popup.show();
    },

    /* ── Uptime ─────────────────────────────────────────────────────────── */
    statusBoxConfig: function (uptime) {
        return {
            xtype:  'box',
            itemId: 'statusBox',
            style:  'margin: 0 0 10px 0;',
            html:   this.statusHtml(uptime)
        };
    },

    isRestarting: function (uptime) {
        var fn  = this,
            now = Date.now();

        if (!fn._restartAt || now >= fn._restartUntil) { return false; }
        // Restart is over once the daemon runs and was started after the click
        if (typeof uptime === 'number' && uptime >= 0 && uptime * 1000 <= (now - fn._restartAt) + 2000) {
            fn._restartAt = null;
            return false;
        }
        return true;
    },

    statusHtml: function (uptime) {
        var label = AS.ARC.util.fontToBold(_S('PIHOLE', 'LABEL_UPTIME')) + ' ';

        if (this.isRestarting(uptime)) {
            return label + '<span style="color:#ef6c00;font-weight:bold;">' + _S('PIHOLE', 'STATUS_RESTARTING') + '</span>';
        }
        if (typeof uptime === 'number' && uptime >= 0) {
            return label + '<span style="color:#2e7d32;font-weight:bold;">' + this.formatDuration(uptime) + '</span>';
        }
        return label + '<span style="color:#c62828;font-weight:bold;">' + _S('PIHOLE', 'STATUS_DOWN') + '</span>';
    },

    formatDuration: function (seconds) {
        var units = [['day', 86400], ['hour', 3600], ['minute', 60]],
            parts = [];

        Ext.each(units, function (u) {
            var n = Math.floor(seconds / u[1]);
            seconds -= n * u[1];
            if (n > 0) { parts.push(n + ' ' + u[0] + (n > 1 ? 's' : '')); }
        });
        if (parts.length === 0) {
            parts.push(seconds + ' second' + (seconds === 1 ? '' : 's'));
        }
        return parts.join(', ');
    },

    markRestarting: function () {
        var fn = this;
        fn._restartAt    = Date.now();
        fn._restartUntil = fn._restartAt + 60000;
        fn.updateStatus(null);
    },

    updateStatus: function (uptime) {
        var fn  = this,
            box = (fn.win && !fn.win.isDestroyed) ? fn.win.down('#statusBox') : null;
        if (box) { box.update(fn.statusHtml(uptime)); }
    },

    startStatus: function () {
        var fn = this;
        fn.stopStatus();
        fn._statusTimer = setInterval(function () { fn.pollStatus(); }, 3000);
    },

    stopStatus: function () {
        var fn = this;
        if (fn._statusTimer) {
            clearInterval(fn._statusTimer);
            fn._statusTimer = null;
        }
    },

    pollStatus: function () {
        var fn = this;

        // Tab changed or window closed
        if (!fn.win || fn.win.isDestroyed || !fn.win.down('#statusBox')) { fn.stopStatus(); return; }

        AS.ARC.ajax({
            url:    AS.ARC.util.getApiUrlWithSid(fn.apiUrl, { act: 'status' }),
            method: 'post',
            success: function (json) { fn.updateStatus(json.uptime); },
            failure: function () {}
        });
    },

    /* ── Layout ─────────────────────────────────────────────────────────── */
    getMainPanel: function () {
        var fn = this;

        return Ext.create('Ext.panel.Panel', {
            itemId: 'cardPanel',
            border: false,
            layout: 'fit'
        });
    }
});

Ext.define('AS.ARC.apps.pihole.main', {
    extend:     'AS.ARC._appBase',
    appTag:     'cappysan-pi-hole',
    title:      'Pi-Hole',
    appMaxNum:  1,
    appOpenNum: 0,
    appIsReady: true,
    appWins:    [],

    createWindow: function () {
        var desktop = this.core.getDesktop(),
            app     = this;

        if ((this.appOpenNum === this.appMaxNum) || !this.appIsReady) {
            this.appWins[0].show();
            return;
        }

        this.appIsReady = false;

        var pihole = Ext.create('AS.ARC.apps.pihole.core', {
            app:     this,
            desktop: desktop,
            id:      this.id + '-' + Ext.id()
        });

        pihole.win.on('render', function () {
            app.appOpenNum++;
            app.appIsReady = true;
        });

        pihole.win.on('beforeclose', function () {
            app.appOpenNum--;
            app.appIsReady = true;
            app.appWins.pop();
        });

        pihole.win.show();
        this.appWins.push(pihole.win);
        return pihole.win;
    }
});
