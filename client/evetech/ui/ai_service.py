"""Native provider/model settings used by classic mode and as a fallback."""

import copy

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QMessageBox, QScrollArea, QVBoxLayout, QWidget)

from .. import ai_profiles
from ..deepseek_shortcut import is_shortcut
from .glass import GlassComboBox, GlassSwitch
from .widgets import button, clear, horizontal, label, panel


DOT_OK = "color: #2e9e68; font-size: 13px;"
DOT_MISSING = "color: #d9534f; font-size: 13px;"


class AIProfilesPanel(QWidget):
    def __init__(self, page, parent=None):
        super().__init__(parent)
        self.page = page
        self._refreshing = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        current_row = horizontal(10)
        current_row.addWidget(label("当前使用的模型", "strong"))
        self.active = GlassComboBox()
        self.active.setAccessibleName("当前使用的模型")
        current_row.addWidget(self.active, 1)
        layout.addLayout(current_row)
        self.cards = QWidget()
        self.cards_layout = QVBoxLayout(self.cards)
        self.cards_layout.setContentsMargins(0, 0, 0, 0)
        self.cards_layout.setSpacing(9)
        layout.addWidget(self.cards)
        self.add_button = button("添加模型提供商", self.add)
        layout.addWidget(self.add_button, 0, Qt.AlignmentFlag.AlignLeft)
        self.status = label("", "muted")
        layout.addWidget(self.status)
        self.active.currentIndexChanged.connect(self.activate)
        page.ai_status.textChanged.connect(self.status.setText)
        self.status.setText(page.ai_status.text())
        self.refresh()

    def refresh(self):
        if self._refreshing:
            return
        self._refreshing = True
        try:
            self.active.blockSignals(True)
            self.active.clear()
            entries = []
            for provider in self.page.ai_profiles:
                for model in provider["models"]:
                    entries.append((provider, model))
                    self.active.addItem(f"{provider['name']} · {model['name'] or model['id']}",
                                        (provider["id"], model["id"]))
            active = self.page.ai_active
            index = -1
            for i, (provider, model) in enumerate(entries):
                if provider["id"] == active.get("provider") and model["id"] == active.get("model"):
                    index = i
                    break
            if index >= 0:
                self.active.setCurrentIndex(index)
            self.active.setEnabled(bool(entries))
            self.active.blockSignals(False)
            clear(self.cards_layout)
            if self.page.values.get("cloud_token"):
                row = QWidget()
                row_layout = QHBoxLayout(row)
                row_layout.setContentsMargins(0, 0, 0, 0)
                row_layout.setSpacing(10)
                dot = QLabel("●")
                dot.setStyleSheet(DOT_OK)
                row_layout.addWidget(dot)
                row_layout.addWidget(label("EveTech 账号", "strong"))
                row_layout.addWidget(label("已登录", "muted"))
                row_layout.addStretch()
                card, card_layout = panel(14, 8)
                card_layout.addWidget(row)
                self.cards_layout.addWidget(card)
            for provider in self.page.ai_profiles:
                self.cards_layout.addWidget(self.provider_card(provider))
            if not self.page.ai_profiles:
                self.cards_layout.addWidget(label("还没有配置模型提供商。添加一个提供商，填入 API 密钥和模型目录后即可使用。", "muted"))
        finally:
            self._refreshing = False

    def provider_card(self, provider):
        card, card_layout = panel(14, 8)
        row = QWidget()
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.setSpacing(10)
        key, _source = self.page._ai_key(provider)
        needs_key = ai_profiles.needs_key(provider)
        ready = (not needs_key) or bool(key)
        dot = QLabel("●")
        dot.setStyleSheet(DOT_OK if ready else DOT_MISSING)
        dot.setToolTip("已配置" if ready else "需要 API 密钥")
        row_layout.addWidget(dot)
        row_layout.addWidget(label(provider["name"], "strong"))
        if provider.get("origin") not in ai_profiles.template_ids():
            row_layout.addWidget(label("自定义", "tag"))
        if provider["id"] == self.page.ai_active.get("provider"):
            row_layout.addWidget(label("当前", "tag"))
        row_layout.addStretch()
        row_layout.addWidget(button("编辑", lambda pid=provider["id"]: self.edit(pid)))
        row_layout.addWidget(button("删除", lambda pid=provider["id"]: self.remove(pid)))
        card_layout.addWidget(row)
        return card

    def activate(self):
        data = self.active.currentData()
        if not data or self._refreshing:
            return
        provider_id, model_id = data
        if (provider_id, model_id) == (self.page.ai_active.get("provider"), self.page.ai_active.get("model")):
            return
        self.page.ai_select_model(provider_id, model_id)

    def edit(self, profile_id):
        dialog = AIProviderDialog(self.page, self, profile_id=profile_id)
        if dialog.exec():
            self.refresh()

    def add(self):
        dialog = AIProviderDialog(self.page, self)
        if dialog.exec():
            self.refresh()

    def remove(self, profile_id):
        profile = self.page._ai_profile(profile_id)
        if profile is None:
            return
        answer = QMessageBox.question(
            self, "删除模型提供商", f"确定删除「{profile['name']}」及其模型目录吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if answer == QMessageBox.StandardButton.Yes:
            self.page.ai_delete_provider(profile_id)


class AIProviderDialog(QDialog):
    def __init__(self, page, parent=None, profile_id=None):
        super().__init__(parent)
        self.page = page
        self.parent_panel = parent
        self.profile_id = profile_id or ""
        self.editing = bool(profile_id)
        self._model_cards = []
        self.setWindowTitle("编辑模型提供商" if self.editing else "添加模型提供商")
        self.resize(760, 760)
        self.setModal(True)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 16, 18, 16)
        outer.setSpacing(12)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        body = QWidget()
        form = QVBoxLayout(body)
        form.setContentsMargins(4, 4, 8, 6)
        form.setSpacing(11)
        scroll.setWidget(body)
        outer.addWidget(scroll, 1)

        self.profile = (copy.deepcopy(page._ai_profile(profile_id)) if self.editing
                        else ai_profiles.blank_profile())
        self.original = copy.deepcopy(self.profile) if self.editing else None

        if not self.editing:
            form.addWidget(label("模板", "strong"))
            self.template = GlassComboBox()
            self.template.setAccessibleName("提供商模板")
            self.template.addItem("自定义 API", "custom")
            for template in page.ai_catalog:
                self.template.addItem(template["name"], template["origin"])
            self.template.currentIndexChanged.connect(self.apply_template)
            form.addWidget(self.template)
        else:
            self.template = None

        self.key_title = horizontal(4)
        self.key_title.addWidget(label("API 密钥", "strong"))
        help_label = QLabel("?")
        help_label.setToolTip("点击保存后，API 密钥会用 Windows 数据保护加密存储在当前用户的数据目录。"
                              "DeepSeek 官方地址的六位快捷码解锁的密钥仍仅在本次会话有效。")
        help_label.setStyleSheet("color: #8b8b93; padding: 0 4px;")
        self.key_title.addWidget(help_label)
        self.key_title.addStretch()
        form.addLayout(self.key_title)
        self.key_edit = QLineEdit()
        self.key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.key_edit.setPlaceholderText("输入 API 密钥（保存后加密存储；DeepSeek 六位快捷码仅本次会话）")
        self.key_edit.textChanged.connect(self.key_changed)
        form.addWidget(self.key_edit)
        self.key_hint = label("", "muted")
        form.addWidget(self.key_hint)
        self.clear_key = False
        self.clear_key_button = button("清除已保存的 API 密钥", self.mark_key_clear, "link")
        form.addWidget(self.clear_key_button, 0, Qt.AlignmentFlag.AlignLeft)
        self.clear_key_button.setVisible(False)

        form.addWidget(label("显示名称", "strong"))
        self.name_edit = QLineEdit(self.profile.get("name", ""))
        self.name_edit.setPlaceholderText("用于在列表中区分提供商")
        form.addWidget(self.name_edit)
        form.addWidget(label("API 地址", "strong"))
        self.url_edit = QLineEdit(self.profile.get("url", ""))
        self.url_edit.textChanged.connect(self.refresh_key_hint)
        form.addWidget(self.url_edit)

        pair = QHBoxLayout()
        pair.setSpacing(16)
        left = QVBoxLayout()
        left.setSpacing(6)
        left.addWidget(label("API 协议", "strong"))
        self.protocol = GlassComboBox()
        self.protocol.setAccessibleName("API 协议")
        for item in page.ai_public_state()["protocols"]:
            self.protocol.addItem(item["label"], item["value"])
        self.protocol.setCurrentIndex(max(self.protocol.findData(self.profile.get("protocol", "openai-chat")), 0))
        self.protocol.currentIndexChanged.connect(self.refresh_key_hint)
        left.addWidget(self.protocol)
        pair.addLayout(left, 1)
        right = QVBoxLayout()
        right.setSpacing(6)
        right.addWidget(label("重试策略", "strong"))
        self.retry = GlassComboBox()
        self.retry.setAccessibleName("重试策略")
        for item in page.ai_public_state()["retries"]:
            self.retry.addItem(item["label"], item["value"])
        self.retry.setCurrentIndex(max(self.retry.findData(self.profile.get("retry", "transient")), 0))
        right.addWidget(self.retry)
        pair.addLayout(right, 1)
        form.addLayout(pair)

        head = QHBoxLayout()
        head.addWidget(label("模型目录", "strong"))
        self.catalog_hint = label("", "muted")
        head.addWidget(self.catalog_hint)
        head.addStretch()
        self.restore_button = button("恢复默认模型", self.restore_defaults)
        self.fetch_button = button("获取可用模型", self.fetch_models)
        head.addWidget(self.restore_button)
        head.addWidget(self.fetch_button)
        form.addLayout(head)
        self.models_layout = QVBoxLayout()
        self.models_layout.setSpacing(9)
        form.addLayout(self.models_layout)
        self.add_model_button = button("＋ 添加模型", self.add_model)
        form.addWidget(self.add_model_button, 0, Qt.AlignmentFlag.AlignLeft)
        self.models_hint = label("", "muted")
        form.addWidget(self.models_hint)
        self.message = label("", "muted")
        form.addWidget(self.message)
        actions = QHBoxLayout()
        actions.addStretch()
        actions.addWidget(button("取消", self.reject))
        actions.addWidget(button("保存", self.save, "primary"))
        outer.addLayout(actions)
        self.refresh_key_hint()
        self.rebuild_models()

    def apply_template(self):
        origin = self.template.currentData() if self.template is not None else self.profile.get("origin", "custom")
        if origin == "custom":
            self.profile = ai_profiles.blank_profile()
        else:
            template = next((item for item in self.page.ai_catalog if item["origin"] == origin), None)
            if template is None:
                return
            self.profile = copy.deepcopy(template)
            self.profile["id"] = ""
        self.name_edit.setText(self.profile.get("name", "自定义 API"))
        self.url_edit.setText(self.profile.get("url", ""))
        self.protocol.setCurrentIndex(max(self.protocol.findData(self.profile.get("protocol", "openai-chat")), 0))
        self.retry.setCurrentIndex(max(self.retry.findData(self.profile.get("retry", "transient")), 0))
        self.key_edit.clear()
        self.rebuild_models()
        self.refresh_key_hint()

    def key_changed(self):
        if self.key_edit.text().strip():
            self.clear_key = False
        self.refresh_key_hint()

    def mark_key_clear(self):
        self.clear_key = not self.clear_key
        if self.clear_key:
            self.key_edit.clear()
        self.refresh_key_hint()

    def refresh_key_hint(self):
        has_key = False
        source = ""
        hint = ""
        if self.original is not None:
            key, source = self.page._ai_key(self.original)
            has_key = bool(key)
            hint = ai_profiles.mask_key(key)
        saved = bool(self.original is not None and source == "saved")
        endpoint_changed = False
        if self.original is not None:
            endpoint_changed = (self.url_edit.text().strip() != self.original.get("url", "")
                                or self.protocol.currentData() != self.original.get("protocol", ""))
        if is_shortcut(self.key_edit.text().strip()):
            self.key_hint.setText("六位快捷码解锁的密钥只在本次会话有效，不会写入本机。")
            self.key_edit.setPlaceholderText("输入新的 API 密钥")
        elif self.key_edit.text().strip():
            self.key_hint.setText("保存时会使用新的 API 密钥。")
            self.key_edit.setPlaceholderText("输入新的 API 密钥")
        elif saved and self.clear_key:
            self.key_hint.setText("保存后会清除已保存的 API 密钥。")
            self.key_edit.setPlaceholderText("保存后将清除已保存的 API 密钥")
        elif has_key and endpoint_changed:
            if saved:
                self.key_hint.setText("API 地址或协议已修改，保存时会清除已保存的旧密钥，请重新填写。")
            else:
                self.key_hint.setText("API 地址或协议已修改，请重新填写 API 密钥。")
            self.key_edit.setPlaceholderText("请输入新的 API 密钥")
        elif has_key:
            suffix = f"（{hint}）" if hint else ""
            if source == "env":
                self.key_hint.setText("使用环境变量中的 API 密钥。")
                self.key_edit.setPlaceholderText(f"使用环境变量中的 API 密钥{suffix}，留空保持不变")
            elif source == "saved":
                self.key_hint.setText("使用已保存的 API key。")
                self.key_edit.setPlaceholderText(f"使用已保存的 API key{suffix}，留空保持不变")
            else:
                self.key_hint.setText("使用本次会话的 API 密钥。")
                self.key_edit.setPlaceholderText(f"使用本次会话的 API 密钥{suffix}，留空保持不变")
        else:
            self.key_hint.setText("API 密钥会在保存后使用 Windows 数据保护存储在本机，仅当前 Windows 用户可用。")
            self.key_edit.setPlaceholderText("输入 API 密钥（保存后加密存储；DeepSeek 六位快捷码仅本次会话）")
        self.clear_key_button.setVisible(saved and not endpoint_changed
                                         and not self.key_edit.text().strip())
        self.clear_key_button.setText("取消清除" if self.clear_key else "清除已保存的 API 密钥")

    def update_catalog_controls(self):
        origin = self.profile.get("origin", "custom")
        has_defaults = origin in ai_profiles.template_ids()
        self.restore_button.setEnabled(has_defaults)
        self.restore_button.setToolTip("" if has_defaults else "自定义提供商没有内置的默认模型目录。")

    def rebuild_models(self):
        clear(self.models_layout)
        self._model_cards = []
        if not self.profile.get("models"):
            self.models_hint.setText("尚未添加模型。")
        else:
            self.models_hint.setText(f"已配置 {len(self.profile['models'])} 个模型。")
        template = next((item for item in self.page.ai_catalog
                         if item["origin"] == self.profile.get("origin")), None)
        self.catalog_hint.setText("使用默认模型目录" if template and template.get("models") == self.profile.get("models")
                                  else "已自定义模型目录")
        for model in self.profile.get("models", []):
            card = ModelEditorCard(model, self.page, self.move_model, self.remove_model)
            self._model_cards.append(card)
            self.models_layout.addWidget(card)
        self.update_catalog_controls()

    def sync_models(self):
        if self._model_cards:
            self.profile["models"] = [card.value() for card in self._model_cards]

    def move_model(self, card, delta):
        self.sync_models()
        try:
            index = self._model_cards.index(card)
        except ValueError:
            return
        target = index + delta
        if not 0 <= target < len(self.profile["models"]):
            return
        models = self.profile["models"]
        models[index], models[target] = models[target], models[index]
        self.rebuild_models()

    def remove_model(self, card):
        self.sync_models()
        try:
            index = self._model_cards.index(card)
        except ValueError:
            return
        del self.profile["models"][index]
        self.rebuild_models()

    def add_model(self):
        self.sync_models()
        self.profile.setdefault("models", []).append({
            "id": "", "name": "", "context_window": "", "max_output_tokens": "",
            "input_types": ["text", "image"], "reasoning": False, "levels": [],
        })
        self.rebuild_models()

    def restore_defaults(self):
        origin = self.profile.get("origin", "custom")
        if origin not in ai_profiles.template_ids():
            self.message.setText("这个提供商没有内置的默认模型目录。")
            return
        self.sync_models()
        try:
            ai_profiles.restore_default_models(self.profile)
        except ai_profiles.ProfileError as error:
            self.message.setText(str(error))
            return
        self.rebuild_models()

    def candidate_profile(self):
        self.sync_models()
        return {
            "id": self.profile_id or "preview",
            "name": self.name_edit.text().strip(),
            "origin": self.profile.get("origin", "custom"),
            "protocol": self.protocol.currentData(),
            "url": self.url_edit.text().strip(),
            "retry": self.retry.currentData(),
            "models": copy.deepcopy(self.profile.get("models", [])),
        }

    def fetch_models(self):
        candidate = self.candidate_profile()
        self.fetch_button.setEnabled(False)
        self.fetch_button.setText("正在获取…")
        self.message.setText("正在获取可用模型…")
        try:
            result = self.page.ai_discover_models(self.profile_id, candidate, self.key_edit.text())
        finally:
            self.fetch_button.setEnabled(True)
            self.fetch_button.setText("获取可用模型")
        if not result.get("ok"):
            self.message.setText(result.get("message") or "读取模型列表失败。")
            return
        found = result.get("models") or []
        added = ai_profiles.merge_models(self.profile, found)
        self.rebuild_models()
        self.message.setText(f"找到 {len(found)} 个可用模型，追加了 {len(added)} 个新模型。")

    def save(self):
        candidate = self.candidate_profile()
        try:
            ai_profiles.validate_profile(candidate)
        except ai_profiles.ProfileError as error:
            self.message.setText(str(error))
            return
        if not self.profile_id:
            candidate["id"] = ""
        if self.page.ai_save_provider(self.profile_id, candidate, self.key_edit.text(), self.clear_key):
            self.accept()
            return
        self.message.setText(self.page.ai_status.text() or "保存失败，请检查提供商设置。")


class ModelEditorCard(QFrame):
    def __init__(self, model, page, on_move, on_remove, parent=None):
        super().__init__(parent)
        self.page = page
        self.on_move = on_move
        self.on_remove = on_remove
        self.model = copy.deepcopy(model)
        self.levels = copy.deepcopy(self.model.get("levels", []))
        self.level_rows = []
        self.setObjectName("Panel")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)
        controls = QHBoxLayout()
        controls.addWidget(label("模型", "strong"))
        controls.addStretch()
        up = button("↑", lambda: self.on_move(self, -1))
        down = button("↓", lambda: self.on_move(self, 1))
        remove = button("删除", lambda: self.on_remove(self))
        for widget in (up, down, remove):
            controls.addWidget(widget)
        layout.addLayout(controls)
        id_row = QHBoxLayout()
        id_row.setSpacing(8)
        self.id_edit = QLineEdit(self.model.get("id", ""))
        self.id_edit.setPlaceholderText("模型 ID")
        self.id_edit.setAccessibleName("模型 ID")
        self.name_edit = QLineEdit(self.model.get("name", ""))
        self.name_edit.setPlaceholderText("显示名称（可选）")
        self.name_edit.setAccessibleName("模型显示名称")
        id_row.addWidget(self.id_edit, 1)
        id_row.addWidget(self.name_edit, 1)
        layout.addLayout(id_row)
        token_row = QHBoxLayout()
        token_row.setSpacing(10)
        self.context_edit = QLineEdit(self.model.get("context_window", ""))
        self.context_edit.setPlaceholderText("上下文窗口，例如 1M")
        self.context_edit.setAccessibleName("上下文窗口")
        self.output_edit = QLineEdit(self.model.get("max_output_tokens", ""))
        self.output_edit.setPlaceholderText("最大输出，例如 128K")
        self.output_edit.setAccessibleName("最大输出 token 数")
        token_row.addWidget(self.context_edit, 1)
        token_row.addWidget(self.output_edit, 1)
        layout.addLayout(token_row)
        input_row = QHBoxLayout()
        input_row.addWidget(label("输入类型", "strong"))
        self.text_input = QCheckBox("文本")
        self.image_input = QCheckBox("图片")
        self.text_input.setChecked("text" in self.model.get("input_types", ["text", "image"]))
        self.image_input.setChecked("image" in self.model.get("input_types", ["text", "image"]))
        input_row.addWidget(self.text_input)
        input_row.addWidget(self.image_input)
        input_row.addStretch()
        layout.addLayout(input_row)
        self.reasoning = GlassSwitch("推理等级")
        self.reasoning.setChecked(bool(self.model.get("reasoning", False)))
        self.reasoning.toggled.connect(self._reasoning_toggled)
        layout.addWidget(self.reasoning)
        self.levels_box = QWidget()
        self.levels_layout = QVBoxLayout(self.levels_box)
        self.levels_layout.setContentsMargins(0, 0, 0, 0)
        self.levels_layout.setSpacing(6)
        layout.addWidget(self.levels_box)
        self._rebuild_levels()
        self.levels_box.setVisible(self.reasoning.isChecked())

    def _sync_levels(self):
        rows = []
        for row in self.level_rows:
            level = row["combo"].currentData()
            if level is None:
                continue
            rows.append({"level": level, "value": row["value"].text().strip()})
        self.levels = rows

    def _rebuild_levels(self):
        clear(self.levels_layout)
        self.level_rows = []
        if not self.levels:
            if self.reasoning.isChecked():
                self.levels = ai_profiles.default_levels()
            else:
                return
        head = QHBoxLayout()
        head.addWidget(label("档位", "small"))
        head.addWidget(label("API 参数值", "small"))
        head.addStretch()
        self.levels_layout.addLayout(head)
        for level in self.levels:
            row = QWidget()
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(0, 0, 0, 0)
            row_layout.setSpacing(7)
            combo = GlassComboBox()
            combo.setAccessibleName("档位")
            for option in ai_profiles.THINKING_LEVELS:
                combo.addItem(option, option)
            combo.setCurrentIndex(max(combo.findData(level.get("level", "off")), 0))
            value = QLineEdit(level.get("value", ""))
            value.setAccessibleName("API 参数值")
            value.setPlaceholderText("API 参数值")
            remove = button("删除", lambda: None)
            row_layout.addWidget(combo)
            row_layout.addWidget(value, 1)
            row_layout.addWidget(remove)
            self.levels_layout.addWidget(row)
            item = {"combo": combo, "value": value, "widget": row}
            self.level_rows.append(item)
            combo.currentIndexChanged.connect(lambda _index, row_data=item: self._level_changed(row_data))
            remove.clicked.connect(lambda _checked=False, row_data=item: self.remove_level(row_data))
        add_button = button("添加档位", self.add_level)
        self.levels_layout.addWidget(add_button)
        for row in self.level_rows:
            self._level_changed(row, update_value=False)

    def _level_changed(self, row, update_value=True):
        combo = row["combo"]
        level = combo.currentData()
        old = row.get("level")
        if old is None:
            old = level
        if update_value:
            current = row["value"].text().strip()
            if level == "off":
                value = ai_profiles.OFF_THINKING_VALUE
                row["value"].setEnabled(False)
            else:
                value = current if current and current not in (old, ai_profiles.OFF_THINKING_VALUE) else level
                row["value"].setEnabled(True)
            row["value"].setText(value)
        else:
            row["value"].setEnabled(level != "off")
        row["level"] = level

    def _reasoning_toggled(self, checked):
        if checked and not self.level_rows:
            self.levels = ai_profiles.default_levels()
            self._rebuild_levels()
        self.levels_box.setVisible(checked)

    def add_level(self):
        self._sync_levels()
        used = {level["level"] for level in self.levels}
        for option in ai_profiles.THINKING_LEVELS:
            if option not in used:
                self.levels.append({"level": option,
                                    "value": ai_profiles.OFF_THINKING_VALUE if option == "off" else option})
                break
        self._rebuild_levels()

    def remove_level(self, row):
        self._sync_levels()
        try:
            index = self.level_rows.index(row)
        except ValueError:
            return
        del self.levels[index]
        self._rebuild_levels()

    def value(self):
        self._sync_levels()
        inputs = []
        if self.text_input.isChecked():
            inputs.append("text")
        if self.image_input.isChecked():
            inputs.append("image")
        self.model = {
            "id": self.id_edit.text().strip(),
            "name": self.name_edit.text().strip() or self.id_edit.text().strip(),
            "context_window": self.context_edit.text().strip(),
            "max_output_tokens": self.output_edit.text().strip(),
            "input_types": inputs,
            "reasoning": self.reasoning.isChecked(),
            "levels": copy.deepcopy(self.levels),
        }
        if not self.model["reasoning"]:
            self.model["levels"] = []
        return copy.deepcopy(self.model)
