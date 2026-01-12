import dearpygui.dearpygui as dpg
import itertools
import json
import os

try:
    import pyperclip
except ImportError:
    print("Note: pyperclip not installed. Install with: pip install pyperclip")
    pyperclip = None


# ----------------------------
# Logic core
# ----------------------------

def b(v) -> int:
    return 1 if bool(v) else 0


class Circuit:
    def __init__(self):
        self.nodes = {}
        self.links = {}

    def add_node(self, node_type, name, x=0, y=0):
        node_id = dpg.generate_uuid()

        node = {
            "id": node_id,
            "type": node_type,
            "name": name,
            "x": x, "y": y,
            "inputs": [],
            "outputs": [],
            "value": False,
            "widgets": {}
        }

        if node_type == "input":
            out_attr = dpg.generate_uuid()
            node["outputs"].append(out_attr)

        elif node_type == "output":
            in_attr = dpg.generate_uuid()
            node["inputs"].append({"attr": in_attr, "connected_to": None})

        elif node_type == "probe":
            in_attr = dpg.generate_uuid()
            out_attr = dpg.generate_uuid()
            node["inputs"].append({"attr": in_attr, "connected_to": None})
            node["outputs"].append(out_attr)

        elif node_type in ["and", "or", "xor", "nand", "nor"]:
            in_attr1 = dpg.generate_uuid()
            in_attr2 = dpg.generate_uuid()
            out_attr = dpg.generate_uuid()
            node["inputs"] = [
                {"attr": in_attr1, "connected_to": None},
                {"attr": in_attr2, "connected_to": None}
            ]
            node["outputs"].append(out_attr)

        elif node_type in ["not", "buffer"]:
            in_attr = dpg.generate_uuid()
            out_attr = dpg.generate_uuid()
            node["inputs"].append({"attr": in_attr, "connected_to": None})
            node["outputs"].append(out_attr)

        self.nodes[node_id] = node
        return node_id

    def connect(self, src_attr, dst_attr):
        src_node = dst_node = None
        dst_input_idx = -1

        for node in self.nodes.values():
            if src_attr in node.get("outputs", []):
                src_node = node
            for i, inp in enumerate(node.get("inputs", [])):
                if inp["attr"] == dst_attr:
                    dst_node = node
                    dst_input_idx = i
                    break

        if not src_node or not dst_node:
            return None

        dst_node["inputs"][dst_input_idx]["connected_to"] = src_attr
        link_id = dpg.generate_uuid()
        self.links[link_id] = (src_attr, dst_attr)
        return link_id

    def disconnect(self, link_id):
        if link_id in self.links:
            src_attr, dst_attr = self.links.pop(link_id)
            for node in self.nodes.values():
                for inp in node.get("inputs", []):
                    if inp["attr"] == dst_attr:
                        inp["connected_to"] = None
                        break

    def evaluate_node(self, node_id, visited=None):
        if visited is None:
            visited = set()

        if node_id in visited:
            return self.nodes[node_id].get("value", False)

        visited.add(node_id)
        node = self.nodes[node_id]

        if node["type"] == "input":
            return node.get("value", False)

        input_values = []
        for inp in node.get("inputs", []):
            if inp["connected_to"] is None:
                input_values.append(False)
            else:
                src_attr = inp["connected_to"]
                src_node = next((n for n in self.nodes.values() if src_attr in n.get("outputs", [])), None)
                if src_node:
                    input_values.append(self.evaluate_node(src_node["id"], visited))
                else:
                    input_values.append(False)

        gate_type = node["type"]
        if gate_type == "and":
            node["value"] = all(input_values) if input_values else False
        elif gate_type == "or":
            node["value"] = any(input_values) if input_values else False
        elif gate_type == "xor":
            node["value"] = sum(input_values) % 2 == 1 if input_values else False
        elif gate_type == "nand":
            node["value"] = not (all(input_values) if input_values else False)
        elif gate_type == "nor":
            node["value"] = not (any(input_values) if input_values else False)
        elif gate_type == "not":
            node["value"] = not input_values[0] if input_values else True
        elif gate_type == "buffer":
            node["value"] = input_values[0] if input_values else False
        elif gate_type in ["output", "probe"]:
            node["value"] = input_values[0] if input_values else False

        return node["value"]

    def evaluate_all(self):
        results = {}
        for node in self.nodes.values():
            if node["type"] in ["output", "probe"]:
                results[node["name"]] = self.evaluate_node(node["id"])
        return results

    def get_truth_table(self):
        inputs = [n for n in self.nodes.values() if n["type"] == "input"]
        # ИЗМЕНЕНИЕ: Добавляем probes в список для отображения
        outputs = [n for n in self.nodes.values() if n["type"] in ["output", "probe"]]

        if not inputs or not outputs:
            return None

        saved_values = {node["id"]: node.get("value", False) for node in inputs}
        table = []
        input_names = [node["name"] for node in inputs]
        output_names = [node["name"] for node in outputs]

        for combo in itertools.product([0, 1], repeat=len(inputs)):
            for node, val in zip(inputs, combo):
                node["value"] = bool(val)

            output_values = []
            for output in outputs:
                output_values.append(int(self.evaluate_node(output["id"])))
            table.append((combo, tuple(output_values)))

        for node in inputs:
            node["value"] = saved_values[node["id"]]

        return {"inputs": input_names, "outputs": output_names, "table": table}

    def show_truth_table(self):
        table_data = self.circuit.get_truth_table()

        if not table_data:
            dpg.set_value("status", "⚠ Need inputs and outputs")
            dpg.set_value("bottom_status", "⚠ Need inputs and outputs")
            return

        if dpg.does_item_exist("truth_table_window"):
            dpg.delete_item("truth_table_window")

        with dpg.window(
                label="Truth Table",
                tag="truth_table_window",
                width=450,
                height=550,
                pos=[1200, 100],
                no_resize=False,
                no_collapse=True,
                no_close=True,
                modal=False
        ):
            # Применяем основную тему
            dpg.bind_item_theme(dpg.last_item(), self.main_theme)

            dpg.add_text("Truth Table", color=self.colors["primary"])
            dpg.add_separator()

            with dpg.group(horizontal=True):
                dpg.add_text("Inputs:", color=self.colors["text_dark"])
                dpg.add_text(", ".join(table_data['inputs']), color=self.colors["success"])

            with dpg.group(horizontal=True):
                dpg.add_text("Outputs:", color=self.colors["text_dark"])
                dpg.add_text(", ".join(table_data['outputs']), color=self.colors["primary"])

            dpg.add_spacer(height=10)

            with dpg.child_window(height=-40, border=False):
                with dpg.table(
                        header_row=True,
                        borders_innerH=True,
                        borders_outerH=True,
                        borders_innerV=True,
                        borders_outerV=True,
                        resizable=True,
                        policy=dpg.mvTable_SizingFixedFit,
                        tag="truth_table_content"
                ):
                    with dpg.theme() as header_theme:
                        with dpg.theme_component(dpg.mvTableHeaderBg):
                            dpg.add_theme_color(dpg.mvThemeCol_Header,
                                                self.colors["bg_card"])  # Используем цвет карточки
                            dpg.add_theme_color(dpg.mvThemeCol_HeaderHovered, self.colors["bg_card"])
                            dpg.add_theme_color(dpg.mvThemeCol_HeaderActive, self.colors["bg_card"])
                            dpg.add_theme_color(dpg.mvThemeCol_Text, self.colors["text_dark"])
                        with dpg.theme_component(dpg.mvTableRowBg):
                            dpg.add_theme_color(dpg.mvThemeCol_TableRowBg, self.colors["bg_card"])
                            dpg.add_theme_color(dpg.mvThemeCol_TableRowBgAlt, self.colors["bg_main"])

                    col_id = dpg.add_table_column(label="#", width_fixed=True, width=40)
                    dpg.bind_item_theme(col_id, header_theme)

                    for inp in table_data["inputs"]:
                        col_id = dpg.add_table_column(label=inp, width_fixed=True, width=60)
                        dpg.bind_item_theme(col_id, header_theme)

                    for out in table_data["outputs"]:
                        col_id = dpg.add_table_column(label=out, width_fixed=True, width=70)
                        dpg.bind_item_theme(col_id, header_theme)

                    dpg.bind_item_theme("truth_table_content", header_theme)

                    for i, (inputs, outputs) in enumerate(table_data["table"]):
                        with dpg.table_row():
                            dpg.add_text(f"{i + 1}", color=self.colors["text_medium"])

                            for val in inputs:
                                dpg.add_text(str(val), color=self.colors["text_dark"])

                            for val in outputs:
                                if val:
                                    dpg.add_text("1", color=self.colors["success"])
                                else:
                                    dpg.add_text("0", color=self.colors["danger"])

            dpg.add_separator()
            with dpg.group(horizontal=True):
                dpg.add_button(
                    label="📋 Copy",
                    width=100,
                    callback=lambda: self.copy_truth_table(table_data)
                )
                dpg.add_spacer()
                dpg.add_button(
                    label="🔄 Refresh",
                    width=100,
                    callback=lambda: self.refresh_truth_table()
                )

    def get_stats(self):
        return {
            "total": len(self.nodes),
            "inputs": len([n for n in self.nodes.values() if n["type"] == "input"]),
            "outputs": len([n for n in self.nodes.values() if n["type"] == "output"]),
            "probes": len([n for n in self.nodes.values() if n["type"] == "probe"]),
            "gates": len([n for n in self.nodes.values() if n["type"] not in ["input", "output", "probe"]]),
            "links": len(self.links)
        }


# ----------------------------
# UI Manager with Fixed Colors
# ----------------------------

class UIManager:
    def __init__(self):
        self.circuit = Circuit()
        self.setup_colors()
        self.setup_themes()
        self.selected_node = None  # Добавляем переменную для хранения выбранного узла

    def setup_themes(self):
        # Основная светлая тема
        with dpg.theme() as self.main_theme:
            with dpg.theme_component(dpg.mvAll):
                dpg.add_theme_color(dpg.mvThemeCol_WindowBg, self.colors["bg_main"])
                dpg.add_theme_color(dpg.mvThemeCol_ChildBg, self.colors["bg_panel"])
                dpg.add_theme_color(dpg.mvThemeCol_Text, self.colors["text_dark"])
                dpg.add_theme_color(dpg.mvThemeCol_Border, self.colors["border"])
                dpg.add_theme_color(dpg.mvThemeCol_FrameBg, self.colors["bg_button"])
                dpg.add_theme_color(dpg.mvThemeCol_FrameBgHovered, self.colors["bg_button_hover"])
                dpg.add_theme_color(dpg.mvThemeCol_FrameBgActive, self.colors["bg_button_active"])
                dpg.add_theme_style(dpg.mvStyleVar_WindowRounding, 6)
                dpg.add_theme_style(dpg.mvStyleVar_ChildRounding, 6)
                dpg.add_theme_style(dpg.mvStyleVar_FrameRounding, 4)
                dpg.add_theme_style(dpg.mvStyleVar_GrabRounding, 4)
                dpg.add_theme_style(dpg.mvStyleVar_WindowPadding, 8, 8)
                dpg.add_theme_style(dpg.mvStyleVar_FramePadding, 6, 4)

        # Тема для кнопок с синим фоном
        with dpg.theme() as self.button_theme:
            with dpg.theme_component(dpg.mvButton):
                dpg.add_theme_color(dpg.mvThemeCol_Button, (41, 128, 185, 255))  # Синий фон
                dpg.add_theme_color(dpg.mvThemeCol_ButtonHovered, (52, 152, 219, 255))
                dpg.add_theme_color(dpg.mvThemeCol_ButtonActive, (31, 97, 141, 255))
                dpg.add_theme_color(dpg.mvThemeCol_Text, self.colors["text_white"])
                dpg.add_theme_style(dpg.mvStyleVar_FrameRounding, 4)
                dpg.add_theme_style(dpg.mvStyleVar_FramePadding, 8, 6)

        # Тема для акцентных кнопок (Truth Table)
        with dpg.theme() as self.accent_button_theme:
            with dpg.theme_component(dpg.mvButton):
                dpg.add_theme_color(dpg.mvThemeCol_Button, self.colors["primary"])
                dpg.add_theme_color(dpg.mvThemeCol_ButtonHovered,
                                    (min(self.colors["primary"][0] + 20, 255),
                                     min(self.colors["primary"][1] + 20, 255),
                                     min(self.colors["primary"][2] + 20, 255), 255))
                dpg.add_theme_color(dpg.mvThemeCol_ButtonActive,
                                    (max(self.colors["primary"][0] - 20, 0),
                                     max(self.colors["primary"][1] - 20, 0),
                                     max(self.colors["primary"][2] - 20, 0), 255))
                dpg.add_theme_color(dpg.mvThemeCol_Text, self.colors["text_white"])
                dpg.add_theme_style(dpg.mvStyleVar_FrameRounding, 4)
                dpg.add_theme_style(dpg.mvStyleVar_FramePadding, 8, 6)

        # Тема для карточек
        with dpg.theme() as self.card_theme:
            with dpg.theme_component(dpg.mvAll):
                dpg.add_theme_color(dpg.mvThemeCol_ChildBg, self.colors["bg_card"])
                dpg.add_theme_style(dpg.mvStyleVar_ChildRounding, 6)
                dpg.add_theme_style(dpg.mvStyleVar_WindowPadding, 10, 10)
                dpg.add_theme_style(dpg.mvStyleVar_ItemSpacing, 8, 6)

        # Тема для заголовков (серый фон)
        with dpg.theme() as self.header_theme:
            with dpg.theme_component(dpg.mvAll):
                dpg.add_theme_color(dpg.mvThemeCol_ChildBg, (245, 245, 245, 255))
                dpg.add_theme_color(dpg.mvThemeCol_Text, self.colors["text_dark"])
                dpg.add_theme_style(dpg.mvStyleVar_ChildRounding, 4)
                dpg.add_theme_style(dpg.mvStyleVar_FramePadding, 8, 6)

        # Тема для правой кнопки мыши в контекстном меню - СИНИЙ ФОН
        with dpg.theme() as self.context_menu_theme:
            with dpg.theme_component(dpg.mvButton):
                dpg.add_theme_color(dpg.mvThemeCol_Button, (41, 128, 185, 255))  # Синий фон
                dpg.add_theme_color(dpg.mvThemeCol_ButtonHovered, (52, 152, 219, 255))
                dpg.add_theme_color(dpg.mvThemeCol_ButtonActive, (31, 97, 141, 255))
                dpg.add_theme_color(dpg.mvThemeCol_Text, (255, 255, 255, 255))  # Белый текст
                dpg.add_theme_style(dpg.mvStyleVar_FrameRounding, 4)
                dpg.add_theme_style(dpg.mvStyleVar_FramePadding, 8, 4)

        # Тема для таблиц (Circuit Functions и Truth Table)
        with dpg.theme() as self.table_theme:
            with dpg.theme_component(dpg.mvTable):
                dpg.add_theme_color(dpg.mvThemeCol_TableHeaderBg, self.colors["bg_card"])
                dpg.add_theme_color(dpg.mvThemeCol_TableRowBg, self.colors["bg_card"])
                dpg.add_theme_color(dpg.mvThemeCol_TableRowBgAlt, self.colors["bg_main"])
                dpg.add_theme_color(dpg.mvThemeCol_Text, self.colors["text_dark"])
                dpg.add_theme_color(dpg.mvThemeCol_Border, self.colors["border"])
                dpg.add_theme_style(dpg.mvStyleVar_CellPadding, 4, 2)

    def create_node_ui(self, node_id, node_type, name, x=250, y=150):
        """Создает UI для узла с УМЕНЬШЕННЫМ расстоянием между панелью и вентилем"""
        node = self.circuit.nodes[node_id]
        input_count = len(node.get("inputs", []))
        output_count = len(node.get("outputs", []))

        # Символы для элементов
        symbols = {
            "input": "→", "output": "←", "probe": "⊙",
            "and": "&", "or": "≥1", "xor": "=1",
            "nand": "&̅", "nor": "≥1̅", "not": "1̅", "buffer": "1"
        }

        # Цвета заголовков
        title_colors = {
            "input": self.colors["input"],
            "output": self.colors["output"],
            "probe": self.colors["probe"],
            "and": self.colors["and"],
            "or": self.colors["or"],
            "xor": self.colors["xor"],
            "nand": self.colors["nand"],
            "nor": self.colors["nor"],
            "not": self.colors["not"],
            "buffer": self.colors["buffer"]
        }

        with dpg.node(parent="node_editor", tag=node_id, label=name, pos=[x, y]):
            # Входные порты
            for i, inp in enumerate(node.get("inputs", [])):
                with dpg.node_attribute(attribute_type=dpg.mvNode_Attr_Input, tag=inp["attr"]):
                    port_label = "In" if input_count == 1 else f"In{i + 1}"
                    dpg.add_text(port_label, color=self.colors["text_medium"])

            # Центральная часть - УМЕНЬШЕНО расстояние
            with dpg.node_attribute(attribute_type=dpg.mvNode_Attr_Static):
                if node_type == "input":
                    # СОЗДАЕМ КВАДРАТНЫЙ ЭЛЕМЕНТ ВМЕСТО CHECKBOX
                    value_btn_id = dpg.generate_uuid()

                    # Создаем кнопку, которая выглядит как цветной квадрат
                    with dpg.group(horizontal=True):
                        dpg.add_spacer(width=3)  # Уменьшено с 5

                        # Создаем тематизированную кнопку
                        with dpg.theme() as btn_theme:
                            with dpg.theme_component(dpg.mvButton):
                                dpg.add_theme_color(dpg.mvThemeCol_Button,
                                                    self.colors["success"])  # Зеленый по умолчанию
                                dpg.add_theme_color(dpg.mvThemeCol_ButtonHovered,
                                                    (min(self.colors["success"][0] + 20, 255),
                                                     min(self.colors["success"][1] + 20, 255),
                                                     min(self.colors["success"][2] + 20, 255), 255))
                                dpg.add_theme_color(dpg.mvThemeCol_ButtonActive,
                                                    (max(self.colors["success"][0] - 20, 0),
                                                     max(self.colors["success"][1] - 20, 0),
                                                     max(self.colors["success"][2] - 20, 0), 255))
                                dpg.add_theme_style(dpg.mvStyleVar_FrameRounding, 2)
                                dpg.add_theme_style(dpg.mvStyleVar_FramePadding, 12, 12)  # Уменьшено с 15,15

                        # Создаем невидимую кнопку, которую будем стилизовать
                        dpg.add_button(
                            label="",
                            tag=value_btn_id,
                            width=25,  # Уменьшено с 30
                            height=25,  # Уменьшено с 30
                            callback=lambda s, a, nid=node_id: self.toggle_input_value(nid)
                        )
                        dpg.bind_item_theme(value_btn_id, btn_theme)
                        dpg.add_spacer(width=3)  # Уменьшено с 5

                    # Сохраняем ID кнопки для обновления цвета
                    node["widgets"]["value_button"] = value_btn_id
                    # Также сохраняем текущий цвет (по умолчанию зеленый = True)
                    node["value"] = True  # По умолчанию 1 (зеленый)
                    node["value_color"] = "success"  # Или "danger" для красного

                elif node_type == "output":
                    text_id = dpg.generate_uuid()
                    dpg.add_text("Out: 0", tag=text_id, color=self.colors["output"])
                    node["widgets"]["value_text"] = text_id

                elif node_type == "probe":
                    text_id = dpg.generate_uuid()
                    dpg.add_text("Probe: 0", tag=text_id, color=self.colors["probe"])
                    node["widgets"]["value_text"] = text_id

                else:
                    # Для вентилей показываем символ
                    symbol = symbols.get(node_type, "")
                    dpg.add_text(f"  {symbol}  ", color=self.colors["text_dark"])

            # Выходные порты
            for i, out_attr in enumerate(node.get("outputs", [])):
                with dpg.node_attribute(attribute_type=dpg.mvNode_Attr_Output, tag=out_attr):
                    port_label = "Out" if output_count == 1 else f"Out{i + 1}"
                    dpg.add_text(port_label, color=self.colors["text_medium"])

        # Применяем цвет узла с УМЕНЬШЕННЫМ padding
        self.set_node_color(node_id, node_type, title_colors.get(node_type, self.colors["primary"]))

    def set_node_color(self, node_id, node_type, color):
        with dpg.theme() as node_theme:
            with dpg.theme_component(dpg.mvNode):
                dpg.add_theme_color(dpg.mvNodeCol_TitleBar, color)
                dpg.add_theme_color(dpg.mvNodeCol_TitleBarHovered, (
                    min(color[0] + 30, 255),
                    min(color[1] + 30, 255),
                    min(color[2] + 30, 255),
                    color[3]
                ))
                dpg.add_theme_color(dpg.mvNodeCol_TitleBarSelected, (
                    min(color[0] + 50, 255),
                    min(color[1] + 50, 255),
                    min(color[2] + 50, 255),
                    color[3]
                ))
                dpg.add_theme_color(dpg.mvNodeCol_NodeBackground, self.colors["bg_node"])
                dpg.add_theme_color(dpg.mvNodeCol_NodeOutline, self.colors["border"])
                dpg.add_theme_style(dpg.mvStyleVar_FrameRounding, 4, category=dpg.mvThemeCat_Nodes)
                dpg.add_theme_style(dpg.mvStyleVar_FrameBorderSize, 1, category=dpg.mvThemeCat_Nodes)
                dpg.add_theme_style(dpg.mvStyleVar_WindowPadding, 4, 2,
                                    category=dpg.mvThemeCat_Nodes)  # Уменьшено с 6,4

        dpg.bind_item_theme(node_id, node_theme)

    def show_node_context_menu(self, node_id, mouse_x, mouse_y):
        """Показывает контекстное меню при правом клике на узел"""
        self.selected_node = node_id

        # Удаляем старое меню, если оно существует
        if dpg.does_item_exist("node_context_menu"):
            dpg.delete_item("node_context_menu")

        # Проверяем, что узел все еще существует
        if node_id not in self.circuit.nodes:
            return

        # Получаем размер окна просмотра
        viewport_width = dpg.get_viewport_width()
        viewport_height = dpg.get_viewport_height()

        # Проверяем, чтобы меню не выходило за границы экрана
        menu_width = 150
        menu_height = 90

        if mouse_x + menu_width > viewport_width:
            mouse_x = viewport_width - menu_width - 10
        if mouse_y + menu_height > viewport_height:
            mouse_y = viewport_height - menu_height - 10

        # Создаем новое контекстное меню
        with dpg.window(
                label="Node Menu",
                tag="node_context_menu",
                width=menu_width,
                height=menu_height,
                show=True,
                no_move=True,
                no_resize=True,
                no_title_bar=True,
                no_scrollbar=True,
                pos=[mouse_x, mouse_y],
                on_close=lambda: dpg.delete_item("node_context_menu")
        ):
            delete_btn = dpg.add_button(
                label="🗑️ Delete Node",
                width=-1,
                callback=lambda: self.delete_selected_node()
            )
            dpg.bind_item_theme(delete_btn, self.context_menu_theme)

            rename_btn = dpg.add_button(
                label="📝 Rename",
                width=-1,
                callback=lambda: self.rename_selected_node()
            )
            dpg.bind_item_theme(rename_btn, self.context_menu_theme)

            cancel_btn = dpg.add_button(
                label="❌ Cancel",
                width=-1,
                callback=lambda: dpg.delete_item("node_context_menu")
            )
            dpg.bind_item_theme(cancel_btn, self.context_menu_theme)

        # Устанавливаем фокус на меню
        dpg.focus_item("node_context_menu")

    def delete_selected_node(self):
        """Удаляет выбранный узел"""
        if self.selected_node is None:
            return

        node_id = self.selected_node
        if node_id not in self.circuit.nodes:
            return

        # Удаляем все связи, связанные с этим узлом
        node = self.circuit.nodes[node_id]
        links_to_remove = []

        # Ищем связи, которые используют атрибуты этого узла
        for link_id, (src_attr, dst_attr) in self.circuit.links.items():
            # Проверяем выходные порты
            if src_attr in node.get("outputs", []):
                links_to_remove.append(link_id)

            # Проверяем входные порты
            for inp in node.get("inputs", []):
                if inp["attr"] == dst_attr:
                    links_to_remove.append(link_id)
                    break

        # Удаляем найденные связи
        for link_id in links_to_remove:
            if dpg.does_item_exist(link_id):
                dpg.delete_item(link_id)
            if link_id in self.circuit.links:
                del self.circuit.links[link_id]

        # Удаляем узел из UI
        if dpg.does_item_exist(node_id):
            dpg.delete_item(node_id)

        # Удаляем узел из circuit
        del self.circuit.nodes[node_id]

        # Скрываем контекстное меню
        if dpg.does_item_exist("node_context_menu"):
            dpg.delete_item("node_context_menu")

        # Обновляем статистику
        self.update_stats()
        self.update_function_table()

        dpg.set_value("status", f"✓ Deleted node")
        dpg.set_value("bottom_status", f"✓ Deleted node")

        self.selected_node = None

    def rename_selected_node(self):
        """Переименовывает выбранный узел"""
        if self.selected_node is None:
            return

        node_id = self.selected_node
        if node_id not in self.circuit.nodes:
            return

        node = self.circuit.nodes[node_id]

        # Создаем модальное окно для ввода нового имени
        if dpg.does_item_exist("rename_window"):
            dpg.delete_item("rename_window")

        with dpg.window(label="Rename Node", tag="rename_window",
                        width=300, height=120, modal=True, no_resize=True):
            dpg.add_text(f"Rename {node['name']}:")
            new_name_input = dpg.add_input_text(default_value=node['name'], width=-1)

            with dpg.group(horizontal=True):
                ok_btn = dpg.add_button(label="OK", width=100,
                                        callback=lambda: self.apply_rename(node_id, dpg.get_value(new_name_input)))
                cancel_btn = dpg.add_button(label="Cancel", width=100,
                                            callback=lambda: dpg.delete_item("rename_window"))
                dpg.bind_item_theme(ok_btn, self.context_menu_theme)
                dpg.bind_item_theme(cancel_btn, self.context_menu_theme)

        # Скрываем контекстное меню
        if dpg.does_item_exist("node_context_menu"):
            dpg.delete_item("node_context_menu")

    def apply_rename(self, node_id, new_name):
        """Применяет новое имя к узлу"""
        if not new_name or node_id not in self.circuit.nodes:
            return

        node = self.circuit.nodes[node_id]
        old_name = node['name']
        node['name'] = new_name

        # Обновляем label узла в UI
        if dpg.does_item_exist(node_id):
            dpg.configure_item(node_id, label=new_name)

        # Обновляем таблицу функций
        self.update_function_table()

        # Закрываем окно
        if dpg.does_item_exist("rename_window"):
            dpg.delete_item("rename_window")

        dpg.set_value("status", f"✓ Renamed {old_name} → {new_name}")
        dpg.set_value("bottom_status", f"✓ Renamed {old_name} → {new_name}")

    def on_right_click(self, sender, app_data):
        """Обработчик правого клика мыши"""
        # Получаем позицию курсора
        mouse_pos = dpg.get_mouse_pos()

        # Сначала скрываем существующее меню
        if dpg.does_item_exist("node_context_menu"):
            dpg.delete_item("node_context_menu")

        # Проверяем, кликнули ли на каком-либо узле
        clicked_node = None

        for node_id in list(self.circuit.nodes.keys()):
            if not dpg.does_item_exist(node_id):
                continue

            # Получаем позицию узла
            node_pos = dpg.get_item_pos(node_id)

            # Получаем реальные размеры узла
            node_size = dpg.get_item_rect_size(node_id)

            # Если размеры равны 0 (узел еще не отрендерен), используем приблизительные размеры
            if node_size[0] == 0 or node_size[1] == 0:
                node_size = (150, 80)  # Приблизительные размеры узла

            # Проверяем, находится ли курсор в пределах узла
            # ВАЖНО: dpg.get_mouse_pos() возвращает глобальные координаты
            # А dpg.get_item_pos() возвращает координаты относительно родительского окна
            # Поэтому нужно преобразовывать координаты

            # Получаем позицию родительского окна (node_editor)
            editor_pos = dpg.get_item_pos("node_editor")

            # Вычисляем позицию узла в глобальных координатах
            global_node_x = editor_pos[0] + node_pos[0]
            global_node_y = editor_pos[1] + node_pos[1]

            # Проверяем попадание
            if (global_node_x <= mouse_pos[0] <= global_node_x + node_size[0] and
                    global_node_y <= mouse_pos[1] <= global_node_y + node_size[1]):
                clicked_node = node_id
                break

        if clicked_node:
            # Показываем контекстное меню для этого узла
            self.show_node_context_menu(clicked_node, mouse_pos[0], mouse_pos[1])

    def copy_truth_table(self, table_data):
        """Копирует таблицу истинности в буфер обмена"""
        if pyperclip is None:
            dpg.set_value("status", "✗ Install pyperclip: pip install pyperclip")
            dpg.set_value("bottom_status", "✗ Install pyperclip: pip install pyperclip")
            return

        try:
            text = "Truth Table\n"
            text += f"Inputs: {', '.join(table_data['inputs'])}\n"
            text += f"Outputs: {', '.join(table_data['outputs'])}\n\n"

            # Заголовки
            headers = ["#"] + table_data['inputs'] + table_data['outputs']
            text += " | ".join(headers) + "\n"
            text += "-" * (len(" | ".join(headers))) + "\n"

            # Данные
            for i, (inputs, outputs) in enumerate(table_data["table"]):
                row = [str(i + 1)] + [str(v) for v in inputs] + [str(v) for v in outputs]
                text += " | ".join(row) + "\n"

            pyperclip.copy(text)
            dpg.set_value("status", "✓ Truth table copied to clipboard")
            dpg.set_value("bottom_status", "✓ Truth table copied to clipboard")
        except Exception as e:
            dpg.set_value("status", f"✗ Error copying: {str(e)}")
            dpg.set_value("bottom_status", f"✗ Error copying: {str(e)}")

    def show_truth_table(self):
        table_data = self.circuit.get_truth_table()

        if not table_data:
            dpg.set_value("status", "⚠ Need inputs and outputs")
            dpg.set_value("bottom_status", "⚠ Need inputs and outputs")
            return

        if dpg.does_item_exist("truth_table_window"):
            dpg.delete_item("truth_table_window")

        # Создаем окно таблицы истинности в правой части
        with dpg.window(label="Truth Table", tag="truth_table_window",
                        width=400, height=600, pos=[1200, 100], no_move=True, no_resize=True):

            # Применяем основную тему
            dpg.bind_item_theme(dpg.last_item(), self.main_theme)

            dpg.add_text("Truth Table", color=self.colors["primary"])
            dpg.add_separator()

            # Информация
            with dpg.group(horizontal=True):
                dpg.add_text("Inputs:", color=self.colors["text_dark"])
                dpg.add_text(", ".join(table_data['inputs']), color=self.colors["success"])

            with dpg.group(horizontal=True):
                dpg.add_text("Outputs:", color=self.colors["text_dark"])
                dpg.add_text(", ".join(table_data['outputs']), color=self.colors["primary"])

            dpg.add_spacer(height=10)

            # Таблица с использованием темы таблиц
            with dpg.child_window(height=-40, border=False):
                with dpg.table(header_row=True, borders_innerH=True, borders_outerH=True,
                               borders_innerV=True, borders_outerV=True, resizable=False,
                               policy=dpg.mvTable_SizingFixedFit, tag="truth_table_content"):

                    # Применяем тему таблицы
                    dpg.bind_item_theme(dpg.last_item(), self.table_theme)

                    # Номер
                    dpg.add_table_column(label="#", width_fixed=True, width=40)

                    # Входы
                    for inp in table_data["inputs"]:
                        dpg.add_table_column(label=inp, width_fixed=True, width=50)

                    # Выходы (включая пробы)
                    for out in table_data["outputs"]:
                        dpg.add_table_column(label=out, width_fixed=True, width=60)

                    # Данные
                    for i, (inputs, outputs) in enumerate(table_data["table"]):
                        with dpg.table_row():
                            dpg.add_text(f"{i + 1}", color=self.colors["text_medium"])

                            for val in inputs:
                                dpg.add_text(str(val), color=self.colors["text_dark"])

                            for val in outputs:
                                if val:
                                    dpg.add_text("1", color=self.colors["success"])
                                else:
                                    dpg.add_text("0", color=self.colors["danger"])

    def refresh_truth_table(self):
        """Обновляет таблицу истинности"""
        if dpg.does_item_exist("truth_table_window"):
            dpg.delete_item("truth_table_window")
        self.show_truth_table()

    def update_outputs(self):
        try:
            results = self.circuit.evaluate_all()

            # Обновляем выходы и зонды
            for node in self.circuit.nodes.values():
                if node["type"] in ["output", "probe"] and "value_text" in node.get("widgets", {}):
                    value = results.get(node["name"], False)
                    if value:
                        text = f"✓ {node['name']}: 1"
                        color = self.colors["success"]
                    else:
                        text = f"✗ {node['name']}: 0"
                        color = self.colors["danger"]
                    dpg.set_value(node["widgets"]["value_text"], text)
                    dpg.configure_item(node["widgets"]["value_text"], color=color)

            self.update_wire_colors()
            self.update_stats()
            self.update_function_table()

            dpg.set_value("status", "✓ Circuit evaluated")
            dpg.set_value("bottom_status", "✓ Circuit evaluated")
        except Exception as e:
            dpg.set_value("status", f"✗ Error: {str(e)}")
            dpg.set_value("bottom_status", f"✗ Error: {str(e)}")

    def toggle_input_value(self, node_id):
        """Переключает значение input узла и обновляет цвет квадрата и схему"""
        if node_id not in self.circuit.nodes:
            return

        node = self.circuit.nodes[node_id]
        if node["type"] != "input":
            return

        # Переключаем значение
        current_value = node.get("value", False)
        new_value = not current_value
        node["value"] = new_value

        # Обновляем цвет квадрата
        value_btn_id = node.get("widgets", {}).get("value_button")
        if value_btn_id and dpg.does_item_exist(value_btn_id):
            # Создаем новую тему с нужным цветом
            with dpg.theme() as new_theme:
                with dpg.theme_component(dpg.mvButton):
                    if new_value:  # True = 1 = зеленый
                        dpg.add_theme_color(dpg.mvThemeCol_Button, self.colors["success"])
                        dpg.add_theme_color(dpg.mvThemeCol_ButtonHovered,
                                            (min(self.colors["success"][0] + 20, 255),
                                             min(self.colors["success"][1] + 20, 255),
                                             min(self.colors["success"][2] + 20, 255), 255))
                        dpg.add_theme_color(dpg.mvThemeCol_ButtonActive,
                                            (max(self.colors["success"][0] - 20, 0),
                                             max(self.colors["success"][1] - 20, 0),
                                             max(self.colors["success"][2] - 20, 0), 255))
                        node["value_color"] = "success"
                    else:  # False = 0 = красный
                        dpg.add_theme_color(dpg.mvThemeCol_Button, self.colors["danger"])
                        dpg.add_theme_color(dpg.mvThemeCol_ButtonHovered,
                                            (min(self.colors["danger"][0] + 20, 255),
                                             min(self.colors["danger"][1] + 20, 255),
                                             min(self.colors["danger"][2] + 20, 255), 255))
                        dpg.add_theme_color(dpg.mvThemeCol_ButtonActive,
                                            (max(self.colors["danger"][0] - 20, 0),
                                             max(self.colors["danger"][1] - 20, 0),
                                             max(self.colors["danger"][2] - 20, 0), 255))
                        node["value_color"] = "danger"

                    dpg.add_theme_style(dpg.mvStyleVar_FrameRounding, 2)
                    dpg.add_theme_style(dpg.mvStyleVar_FramePadding, 12, 12)  # Уменьшено

            # Применяем новую тему
            dpg.bind_item_theme(value_btn_id, new_theme)

        # КРИТИЧЕСКО ВАЖНО: Вызываем пересчет всей схемы
        self.update_outputs()

        # Обновляем статус
        dpg.set_value("status", f"✓ Input {'1 (Green)' if new_value else '0 (Red)'}")
        dpg.set_value("bottom_status", f"✓ Input {'1 (Green)' if new_value else '0 (Red)'}")

    def update_wire_colors(self):
        for link_id, (src_attr, _) in self.circuit.links.items():
            src_node = next((n for n in self.circuit.nodes.values() if src_attr in n.get("outputs", [])), None)
            if src_node:
                signal_value = src_node.get("value", False)
                wire_color = self.colors["wire_on"] if signal_value else self.colors["wire_off"]

                with dpg.theme() as wire_theme:
                    with dpg.theme_component(dpg.mvNodeLink):
                        dpg.add_theme_color(dpg.mvNodeCol_Link, wire_color)
                        dpg.add_theme_style(dpg.mvNodeStyleVar_LinkThickness, 2.0)

                if dpg.does_item_exist(link_id):
                    dpg.bind_item_theme(link_id, wire_theme)

    def update_function_table(self):
        """Обновляет таблицу логических функций"""
        if not dpg.does_item_exist("function_table"):
            return

        # Очищаем таблицу (кроме заголовков)
        children = dpg.get_item_children("function_table", 1)
        for child in children[1:]:  # Пропускаем первый элемент (заголовок)
            dpg.delete_item(child)

        # Собираем информацию о входах и выходах
        inputs = [n for n in self.circuit.nodes.values() if n["type"] == "input"]
        outputs = [n for n in self.circuit.nodes.values() if n["type"] in ["output", "probe"]]

        if not inputs or not outputs:
            with dpg.table_row(parent="function_table"):
                dpg.add_text("No inputs/outputs", color=self.colors["text_light"])
            return

        # Добавляем строки с текущими значениями
        for output in outputs:
            with dpg.table_row(parent="function_table"):
                dpg.add_text(output["name"], color=self.colors["output"])

                # Получаем значение выхода
                value = output.get("value", False)
                value_text = "1" if value else "0"
                value_color = self.colors["success"] if value else self.colors["danger"]
                dpg.add_text(value_text, color=value_color)

                # Показываем от каких входов зависит
                if output["inputs"] and output["inputs"][0]["connected_to"]:
                    src_attr = output["inputs"][0]["connected_to"]
                    src_node = next((n for n in self.circuit.nodes.values() if src_attr in n.get("outputs", [])), None)
                    if src_node:
                        dpg.add_text(f"← {src_node['name']}", color=self.colors["text_medium"])
                    else:
                        dpg.add_text("Not connected", color=self.colors["text_light"])
                else:
                    dpg.add_text("Not connected", color=self.colors["text_light"])

    def create_tool_button(self, label, icon, callback, user_data=None, accent=False):
        """Создает стилизованную кнопку"""
        with dpg.group(horizontal=True):
            dpg.add_text(icon)
            # Фиксируем ширину кнопки, чтобы не расширялась
            btn = dpg.add_button(label=label, width=180, height=32,
                                 callback=callback, user_data=user_data)
            theme = self.accent_button_theme if accent else self.button_theme
            dpg.bind_item_theme(btn, theme)
        return btn

    def add_input(self):
        input_count = len([n for n in self.circuit.nodes.values() if n["type"] == "input"])
        name = f"IN{input_count + 1}"
        node_id = self.circuit.add_node("input", name)
        if node_id:
            self.create_node_ui(node_id, "input", name, 100, 100 + input_count * 100)
            self.update_stats()
            self.update_function_table()
            dpg.set_value("status", f"✓ Added input {name}")
            dpg.set_value("bottom_status", f"✓ Added input {name}")

    def add_output(self):
        output_count = len([n for n in self.circuit.nodes.values() if n["type"] == "output"])
        name = f"OUT{output_count + 1}"
        node_id = self.circuit.add_node("output", name)
        if node_id:
            self.create_node_ui(node_id, "output", name, 800, 100 + output_count * 100)
            self.update_stats()
            self.update_function_table()
            dpg.set_value("status", f"✓ Added output {name}")
            dpg.set_value("bottom_status", f"✓ Added output {name}")

    def add_probe(self):
        probe_count = len([n for n in self.circuit.nodes.values() if n["type"] == "probe"])
        name = f"PROBE{probe_count + 1}"
        node_id = self.circuit.add_node("probe", name)
        if node_id:
            self.create_node_ui(node_id, "probe", name, 800, 300 + probe_count * 100)
            self.update_stats()
            self.update_function_table()
            dpg.set_value("status", f"✓ Added probe {name}")
            dpg.set_value("bottom_status", f"✓ Added probe {name}")

    def add_gate(self, gate_type):
        if gate_type is None:
            return

        gate_count = len([n for n in self.circuit.nodes.values() if n["type"] == gate_type])
        name = f"{gate_type.upper()}{gate_count + 1}"

        node_id = self.circuit.add_node(gate_type, name)
        if node_id:
            x = 400 + (gate_count % 4) * 150
            y = 150 + (gate_count // 4) * 120
            self.create_node_ui(node_id, gate_type, name, x, y)
            self.update_stats()
            dpg.set_value("status", f"✓ Added {gate_type.upper()} gate")
            dpg.set_value("bottom_status", f"✓ Added {gate_type.upper()} gate")

    def on_link_created(self, sender, app_data):
        src_attr, dst_attr = app_data
        link_id = self.circuit.connect(src_attr, dst_attr)

        if link_id:
            dpg.add_node_link(src_attr, dst_attr, parent=sender, tag=link_id)
            self.update_outputs()
            dpg.set_value("status", "🔗 Connection created")
            dpg.set_value("bottom_status", "🔗 Connection created")

    def on_link_deleted(self, sender, app_data):
        link_id = app_data
        self.circuit.disconnect(link_id)
        self.update_outputs()
        dpg.set_value("status", "✗ Connection removed")
        dpg.set_value("bottom_status", "✗ Connection removed")

    def clear_circuit(self):
        if dpg.does_item_exist("node_editor"):
            dpg.delete_item("node_editor", children_only=True)

        self.circuit = Circuit()
        self.update_stats()
        self.update_function_table()
        dpg.set_value("status", "✓ Circuit cleared")
        dpg.set_value("bottom_status", "✓ Circuit cleared")

    def update_stats(self):
        stats = self.circuit.get_stats()

        if dpg.does_item_exist("node_count"):
            dpg.set_value("node_count", str(stats["total"]))
            dpg.set_value("link_count", str(stats["links"]))
            dpg.set_value("input_count", str(stats["inputs"]))
            dpg.set_value("output_count", str(stats["outputs"]))
            dpg.set_value("gate_count", str(stats["gates"]))

    def setup_colors(self):
        # Основной фон
        bg_color = (208, 166, 149, 255)  # #d0a695 в RGBA

        # Светлая цветовая палитра с теплым фоном
        self.colors = {
            # Основные цвета
            "primary": (41, 128, 185, 255),  # Синий
            "secondary": (52, 152, 219, 255),  # Голубой
            "success": (39, 174, 96, 255),  # Зеленый
            "warning": (241, 196, 15, 255),  # Желтый
            "danger": (231, 76, 60, 255),  # Красный

            # Фоны - теплый цвет #d0a695
            "bg_main": bg_color,
            "bg_panel": bg_color,
            "bg_card": (216, 178, 163, 255),  # Немного темнее основного
            "bg_node": (255, 255, 255, 255),  # Белый для узлов
            "bg_button": (41, 128, 185, 255),  # СИНИЙ фон для кнопок
            "bg_button_hover": (52, 152, 219, 255),  # Светло-синий при наведении
            "bg_button_active": (31, 97, 141, 255),  # Темно-синий при нажатии

            # Границы и текст
            "border": (190, 150, 135, 255),  # Светло-коричневые границы
            "border_dark": (180, 140, 125, 255),  # Темнее границы
            "text_dark": (60, 60, 60, 255),  # Темный текст
            "text_medium": (100, 100, 100, 255),  # Средний текст
            "text_light": (140, 140, 140, 255),  # Светлый текст
            "text_white": (255, 255, 255, 255),  # Белый текст

            # Цвета элементов
            "input": (66, 133, 91, 255),  # Зеленый
            "output": (66, 133, 244, 255),  # Синий
            "probe": (142, 68, 173, 255),  # Фиолетовый
            "and": (230, 126, 34, 255),  # Оранжевый
            "or": (231, 76, 60, 255),  # Красный
            "xor": (149, 165, 166, 255),  # Серый
            "nand": (241, 196, 15, 255),  # Желтый
            "nor": (192, 57, 43, 255),  # Темно-красный
            "not": (192, 57, 43, 255),  # Темно-красный
            "buffer": (127, 140, 141, 255),  # Серый

            # Провода
            "wire_on": (39, 174, 96, 255),  # Зеленый (сигнал 1)
            "wire_off": (231, 76, 60, 255),  # Красный (сигнал 0)
            "wire_neutral": (189, 195, 199, 255),  # Серый (нет сигнала)
        }


# ----------------------------
# Main Application with Fixed Layout
# ----------------------------

def main():
    dpg.create_context()
    dpg.create_viewport(title='Logic Circuit Simulator',
                        width=1600, height=900,
                        min_width=1200, min_height=700)

    ui = UIManager()

    # Главное окно
    with dpg.window(label="Logic Simulator", tag="main_window",
                    width=1600, height=900, no_title_bar=True, no_move=True):

        # Верхняя панель с серым фоном
        with dpg.group(horizontal=True):
            with dpg.child_window(width=-1, height=40, border=False):
                dpg.bind_item_theme(dpg.last_item(), ui.header_theme)
                with dpg.group(horizontal=True):
                    dpg.add_text("⚡ Logic Circuit Simulator",
                                 color=ui.colors["primary"],
                                 indent=10)
                    dpg.add_spacer()
                    # УБРАНЫ кнопки Help и Settings

        # Основная область
        with dpg.group(horizontal=True, height=-40):

            # ЛЕВАЯ ЧАСТЬ: Элементы схемы и таблица функций
            with dpg.child_window(width=400, height=-1, border=True):
                dpg.bind_item_theme(dpg.last_item(), ui.card_theme)

                # Быстрые действия - УБРАНА кнопка Run
                dpg.add_text("Quick Actions", color=ui.colors["primary"])
                with dpg.group(horizontal=True):
                    # Только кнопка Clear остается
                    clear_btn = dpg.add_button(label="🧹 Clear", width=120, height=32,
                                               callback=lambda: ui.clear_circuit())
                    dpg.bind_item_theme(clear_btn, ui.button_theme)

                dpg.add_spacer(height=15)

                # Таблица функций с общим цветом программы
                dpg.add_text("Circuit Functions", color=ui.colors["primary"])
                with dpg.child_window(height=250, border=True):
                    # Создаем таблицу с фиксированными колонками
                    with dpg.table(header_row=True, tag="function_table",
                                   borders_innerH=True, borders_outerH=True,
                                   resizable=False, policy=dpg.mvTable_SizingFixedFit):
                        # Применяем тему таблицы
                        dpg.bind_item_theme(dpg.last_item(), ui.table_theme)

                        dpg.add_table_column(label="Output", width_fixed=True, width=80)
                        dpg.add_table_column(label="Value", width_fixed=True, width=60)
                        dpg.add_table_column(label="Source", width_fixed=True, width=140)
                        # Строки будут добавляться динамически

                dpg.add_spacer(height=15)

                # Элементы схемы с синими кнопками
                dpg.add_text("Add Elements", color=ui.colors["primary"])

                # Input/Output секция
                with dpg.group(horizontal=False):
                    ui.create_tool_button("Input", "→", lambda s, a: ui.add_input())
                    ui.create_tool_button("Output", "←", lambda s, a: ui.add_output())
                    ui.create_tool_button("Probe", "⊙", lambda s, a: ui.add_probe())

                dpg.add_spacer(height=10)

                # Logic Gates секция
                dpg.add_text("Logic Gates", color=ui.colors["primary"])
                with dpg.group(horizontal=False):
                    gates = [
                        ("AND", "and", "&"),
                        ("NAND", "nand", "&̅"),
                        ("OR", "or", "≥1"),
                        ("NOR", "nor", "≥1̅"),
                        ("XOR", "xor", "=1"),
                        ("NOT", "not", "1̅"),
                        ("BUFFER", "buffer", "1")
                    ]

                    for label, gate_type, icon in gates:
                        ui.create_tool_button(label, icon,
                                              lambda s, a, gt=gate_type: ui.add_gate(gt),
                                              user_data=gate_type)

            # ЦЕНТРАЛЬНАЯ ЧАСТЬ: Редактор схемы
            with dpg.child_window(width=-400, height=-1, border=True):
                # Панель инструментов редактора
                with dpg.group(horizontal=True, height=40):
                    truth_btn = dpg.add_button(label="📊 Truth Table", width=120, height=32,
                                               callback=lambda: ui.show_truth_table())
                    dpg.bind_item_theme(truth_btn, ui.accent_button_theme)
                    dpg.add_spacer()
                    dpg.add_text("Circuit Editor", color=ui.colors["text_dark"])

                # Область редактирования схемы
                with dpg.child_window(width=-1, height=-40, border=False):
                    # ИЗМЕНЕНО: убран параметр minimap
                    with dpg.node_editor(tag="node_editor",
                                         callback=ui.on_link_created,
                                         delink_callback=ui.on_link_deleted):
                        pass

            # ПРАВАЯ ЧАСТЬ: Статистика и информация
            with dpg.child_window(width=300, height=-1, border=True):
                dpg.bind_item_theme(dpg.last_item(), ui.card_theme)

                # Статистика в карточках
                dpg.add_text("Statistics", color=ui.colors["primary"])

                # Карточки статистики
                stats_data = [
                    ("📊 Total Nodes", "node_count", ui.colors["primary"]),
                    ("🔗 Connections", "link_count", ui.colors["secondary"]),
                    ("📥 Inputs", "input_count", ui.colors["success"]),
                    ("📤 Outputs", "output_count", ui.colors["warning"]),
                    ("⚙️ Gates", "gate_count", ui.colors["danger"])
                ]

                for label, tag, color in stats_data:
                    with dpg.child_window(height=55, border=True):
                        with dpg.group(horizontal=True):
                            dpg.add_text(label, color=ui.colors["text_dark"])
                            dpg.add_spacer()
                            dpg.add_text("0", tag=tag, color=color)

                dpg.add_spacer(height=15)

                # Статус
                dpg.add_text("Status", color=ui.colors["primary"])
                with dpg.child_window(height=80, border=True):
                    dpg.add_text("✓ Ready", tag="status", color=ui.colors["success"])

                dpg.add_spacer(height=15)

                # Инструкции
                dpg.add_text("Instructions", color=ui.colors["primary"])
                with dpg.child_window(height=180, border=True):
                    dpg.add_text(
                        "• Drag nodes to move around\n• Connect outputs to inputs\n• Click on node header for menu",
                        color=ui.colors["text_medium"], wrap=280)

        # Нижняя панель статуса с серым фоном
        with dpg.group(horizontal=True, height=30):
            with dpg.child_window(width=-1, height=-1, border=False):
                dpg.bind_item_theme(dpg.last_item(), ui.header_theme)
                with dpg.group(horizontal=True):
                    dpg.add_text("Status: ", color=ui.colors["text_dark"])
                    dpg.add_text("Ready", tag="bottom_status", color=ui.colors["success"])
                    dpg.add_spacer()
                    dpg.add_text("Logic Circuit Simulator v1.0", color=ui.colors["text_medium"])

    # Применяем тему
    dpg.bind_theme(ui.main_theme)

    # Регистрируем глобальный обработчик правого клика
    with dpg.handler_registry():
        dpg.add_mouse_click_handler(button=dpg.mvMouseButton_Right, callback=ui.on_right_click)

    # Настройка и запуск
    dpg.setup_dearpygui()
    dpg.show_viewport()
    dpg.set_primary_window("main_window", True)

    # Запуск
    dpg.start_dearpygui()
    dpg.destroy_context()


if __name__ == "__main__":
    main()