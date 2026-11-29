import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs as Dialogs
import QtQuick.Controls.Material
import QtQuick.Layouts

ApplicationWindow {
    id: win
    visible: true
    title: "Nitro Native"
    width: 1010; height: 735
    minimumWidth: 640; minimumHeight: 510
    color: "#141517"
    Material.theme: Material.Dark
    Material.accent: "#ff9259"
    font.family: "sans-serif"
    property color orange: "#ff9259"
    property color muted: "#b7b9bd"
    property var info: controller ? controller.state : ({})
    property var tele: info.telemetry || ({})
    property var gpu: tele.gpu || ({})
    property var settings: ({})
    property var controlKeys: []
    property var history: []
    property bool fahrenheit: false
    property int metric: 0
    property string page: tabs.currentIndex === 0 ? "monitor" : "controls"
    property bool hasTemp: metric === 0
    function fmt(v, digits) { return v === undefined || v === null ? "—" : Number(v).toFixed(digits || 0) }
    function temp(v) { return v === undefined || v === null ? "—" : fmt(fahrenheit ? 32 + 1.8 * v : v) }
    function fieldName(k) {
        let zone = /^zone([1-4])_(brightness|color)$/.exec(k)
        if (zone) return "Zona " + zone[1] + (zone[2] === "brightness" ? " · brillo" : " · color RGB")
        return ({profile:"Perfil térmico",fan1:"Ventilador 1",fan2:"Ventilador 2",
            brightness:"Brillo del teclado",lighting:"Iluminación RGB",backlight_timeout:"Temporizador del teclado",
            charge_end:"Fin de carga (%)",
            battery_limiter:"Límite de batería",usb_charging:"Carga USB con el equipo apagado",
            lcd_override:"LCD overdrive",boot_animation_sound:"Animación y sonido al arrancar"})[k] || k
    }
    function label(k, x) {
        if (k === "profile") return ({"low-power":"Eco","quiet":"Silencioso","balanced":"Equilibrado",
            "balanced-performance":"Rendimiento","performance":"Turbo"})[x] || x
        if (k === "fan1" || k === "fan2") return ({"2":"Automático","0":"Máximo"})[x] || x
        return x
    }
    Connections {
        target: controller
        function onChanged() {
            let controls = controller.state.controls || {}
            if (JSON.stringify(controls)!==JSON.stringify(win.settings)) win.settings=controls
            let keys = Object.keys(controls).sort()
            if (keys.join()!==win.controlKeys.join()) win.controlKeys=keys
            let s = controller.state.telemetry
            if (s) {
                let a = win.history.slice(-89)
                a.push([s.cpu_celsius,s.gpu.celsius,s.cpu_percent,s.gpu.percent,
                        s.fans_rpm.fan1,s.fans_rpm.fan2,s.cpu_mhz,s.gpu.mhz,
                        s.ram_used == null ? null : s.ram_used / 1073741824,null])
                win.history = a
                chart.requestPaint()
            }
        }
        function onNotice(msg) { feedback.text=msg; notice.open() }
        function onPreview(msg) { proposal.text=msg; confirm.open() }
    }
    Dialogs.ColorDialog {
        id: keyboardPicker; objectName: "keyboardColorDialog"
        title: "Elegir color del teclado"
        onAccepted: controller.planColor(selectedColor.toString())
    }
    Dialog {
        id: confirm; anchors.centerIn: parent; modal: true
        implicitWidth: Math.min(win.width-40, 480)
        objectName: "previewDialog"
        title: "Vista previa del cambio"
        contentItem: Label { id: proposal; padding: 12; wrapMode: Text.Wrap; color: "#f3f3f3" }
        footer: DialogButtonBox {
            Button { text: "Cerrar"; DialogButtonBox.buttonRole: DialogButtonBox.RejectRole }
            Button { text: demoMode ? "Aplicar en simulación" : "Aplicar"; visible: !readOnlySession
                     DialogButtonBox.buttonRole: DialogButtonBox.AcceptRole }
            onAccepted: { controller.confirm(); confirm.close() }
            onRejected: confirm.close()
        }
    }
    Dialog {
        id: notice; anchors.centerIn: parent; modal: true; title: "Nitro Native"
        implicitWidth: Math.min(win.width-40, 550); standardButtons: Dialog.Close
        contentItem: Label { id: feedback; wrapMode: Text.Wrap; padding: 10 }
    }
    component Card: Rectangle {
        color: "#202225"; radius: 10; border.width: 1; border.color: "#323438"
    }
    component Measure: Card {
        id: measure; required property string name; required property string value; property string unit: ""
        Layout.fillWidth: true; Layout.preferredWidth: 210; Layout.preferredHeight: 94
        Column {
            anchors.left: parent.left; anchors.verticalCenter: parent.verticalCenter; anchors.leftMargin: 16
            spacing: 5
            Label { text: measure.name; color: win.muted; font.pixelSize: 13 }
            Row { spacing: 6
                Label { text: measure.value; font.pixelSize: 27; font.bold: true }
                Label { text: measure.unit; color: win.muted; anchors.baseline: parent.children[0].baseline }
            }
        }
    }
    ColumnLayout {
        anchors.fill: parent; anchors.margins: width < 780 ? 16 : 26; spacing: 12
        RowLayout {
            Layout.fillWidth: true; spacing: 12
            Rectangle {
                Layout.preferredWidth: 5; Layout.preferredHeight: 42; radius: 2; color: win.orange
            }
            ColumnLayout { spacing: 2
                Label { text: "Nitro Native"; font.pixelSize: 28; font.bold: true }
                Label { text: (win.info.dmi || {}).product_name || "Leyendo equipo…"; color: win.muted }
            }
            Item { Layout.fillWidth: true }
            Label { text: demoMode ? "Simulación" : (win.info.service || "Conectando…"); color: win.orange }
        }
        TabBar {
            id: tabs; objectName: "tabs"; Layout.fillWidth: true
            TabButton { text: "Monitor" }
            TabButton { text: "Controles" }
        }
        StackLayout {
            currentIndex: tabs.currentIndex; Layout.fillWidth: true; Layout.fillHeight: true
            ScrollView {
                id: mon; clip: true; contentWidth: availableWidth
                ColumnLayout { width: mon.availableWidth; spacing: 12
                    GridLayout {
                        Layout.fillWidth: true; columns: win.width < 760 ? 2 : 4; rowSpacing: 10; columnSpacing: 10
                        Measure { name: "CPU"; value: win.temp(win.tele.cpu_celsius); unit: win.fahrenheit ? "°F" : "°C" }
                        Measure { name: "GPU"; value: win.temp(win.gpu.celsius); unit: win.fahrenheit ? "°F" : "°C" }
                        Measure { name: "Ventilador 1"; value: win.fmt((win.tele.fans_rpm||{}).fan1); unit: "RPM" }
                        Measure { name: "Ventilador 2"; value: win.fmt((win.tele.fans_rpm||{}).fan2); unit: "RPM" }
                    }
                    Card {
                        Layout.fillWidth: true; Layout.preferredHeight: 257
                        ColumnLayout { anchors.fill: parent; anchors.margins: 16; spacing: 5
                            RowLayout { Layout.fillWidth: true
                                Label { text: "Historial"; font.pixelSize: 20; font.bold: true }
                                Item { Layout.fillWidth: true }
                                ComboBox { Layout.preferredWidth: 174; model: ["Temperatura","Uso","Ventilación","Frecuencia","RAM"]; onActivated: {
                                    win.metric = currentIndex; chart.requestPaint() } }
                            }
                            Canvas {
                                id: chart; Layout.fillWidth: true; Layout.fillHeight: true
                                onWidthChanged: requestPaint()
                                onHeightChanged: requestPaint()
                                onPaint: {
                                    let c = getContext("2d"); c.clearRect(0,0,width,height)
                                    let n=win.metric*2, hist=win.history, vals=[], t=win.metric===0
                                    for (let row of hist) for(let j=0;j<2;j++)
                                        if (typeof row[n+j]==="number") vals.push(row[n+j])
                                    let ymax = Math.max(1,...vals)
                                    if (win.metric===1) ymax=100
                                    else if (t) ymax=Math.max(80,Math.ceil(ymax/10)*10)
                                    else if (win.metric===2 || win.metric===3) ymax=Math.ceil(ymax/500)*500
                                    else ymax=Math.ceil(ymax)
                                    const h=height-12, left=50, w=width-left-6
                                    c.font="11px sans-serif"; c.textAlign="right"
                                    for(let g=0;g<4;g++) {
                                        let y=6+h*g/3, v=ymax*(1-g/3)
                                        c.strokeStyle="#383b40"; c.lineWidth=1; c.beginPath(); c.moveTo(left,y); c.lineTo(width,y); c.stroke()
                                        c.fillStyle="#b0b1b4"; c.fillText(String(Math.round(t && win.fahrenheit ? 32+v*1.8 : v)),left-8,y+3)
                                    }
                                    for(let j=0;j<2;j++) {
                                        c.strokeStyle=j ? "#70cce1" : "#ff9259"; c.lineWidth=2; c.beginPath()
                                        let connected=false
                                        for(let i=0;i<hist.length;i++){
                                            let v=hist[i][n+j]
                                            if(typeof v!=="number"){connected=false;continue}
                                            let x=left+w*(90-hist.length+i)/89, y=6+h*(1-v/ymax)
                                            if(connected) c.lineTo(x,y); else c.moveTo(x,y)
                                            connected=true
                                            if(i===hist.length-1) c.fillRect(x-1,y-1,2,2)
                                        }
                                        c.stroke()
                                    }
                                }
                            }
                            RowLayout {
                                Label { text: win.metric===4 ? "RAM (GiB)" : win.metric===2 ? "Ventilador 1 (RPM)" : "CPU"; color: win.orange }
                                Label { visible: win.metric!==4; text: win.metric===2 ? "Ventilador 2 (RPM)" : "GPU"; color: "#70cce1" }
                                Item {Layout.fillWidth:true}
                                Label { text: ["Temperatura ("+(win.fahrenheit?"°F":"°C")+")","Uso (%)","Velocidad","Frecuencia (MHz)","Memoria"][win.metric]; color: win.muted }
                            }
                        }
                    }
                    GridLayout { Layout.fillWidth: true; columns: win.width < 760 ? 2 : 4; columnSpacing: 10
                        Measure { name: "Uso CPU"; value: win.fmt(win.tele.cpu_percent,1); unit:"%" }
                        Measure { name: "Uso GPU"; value: win.fmt(win.gpu.percent); unit:"%" }
                        Measure { name: "Frecuencia CPU"; value: win.fmt(win.tele.cpu_mhz); unit:"MHz" }
                        Measure { name: "Frecuencia GPU"; value: win.fmt(win.gpu.mhz); unit:"MHz" }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        Label { text: "RAM   "+win.fmt(win.tele.ram_used == null ? null : win.tele.ram_used/1073741824,1)+" / "+win.fmt(win.tele.ram_total == null ? null : win.tele.ram_total/1073741824,1)+" GiB"; color: win.muted }
                        Item { Layout.fillWidth:true }
                        CheckBox { text:"°F"; onToggled:{win.fahrenheit=checked;chart.requestPaint()} }
                        Button { text:"Limpiar historial"; onClicked:{win.history=[];chart.requestPaint()} }
                    }
                    Label { text: (win.gpu.name || "GPU NVIDIA") + " · " + (win.gpu.state || "sin datos"); color: win.muted }
                }
            }
            ScrollView {
                id: conf; clip: true; contentWidth: availableWidth
                ColumnLayout { width:conf.availableWidth; spacing:10
                    Label { text:"Ajustes del equipo"; font.pixelSize:21; font.bold:true }
                    Card {
                        objectName: "keyboardColorCard"
                        visible: Boolean(win.info.color_backend)
                        Layout.fillWidth: true; implicitHeight: 68
                        RowLayout {
                            anchors.fill: parent; anchors.margins: 14; spacing: 12
                            Rectangle {
                                Layout.preferredWidth: 36; Layout.preferredHeight: 36; radius: 6
                                color: win.info.chosen_color || "#a00000"
                                border.color: "#a9a9ab"
                            }
                            ColumnLayout {
                                Layout.fillWidth: true; spacing: 2
                                Label { text: "Color del teclado"; font.bold: true }
                                Label { text: (win.info.chosen_color || "#a00000").toUpperCase(); color: win.muted }
                            }
                            Button {
                                objectName: "chooseKeyboardColor"; text: "Elegir color…"
                                onClicked: {
                                    keyboardPicker.selectedColor = win.info.chosen_color || "#a00000"
                                    keyboardPicker.open()
                                }
                            }
                        }
                    }
                    Button {
                        text: "Encender teclado…"
                        visible: Boolean((win.settings.lighting || {}).available || (win.settings.brightness || {}).available
                            || [1,2,3,4].every(i => (win.settings["zone"+i+"_color"] || {}).available
                                               && (win.settings["zone"+i+"_brightness"] || {}).available))
                        onClicked: controller.keyboardOn()
                    }
                    Label {
                        Layout.fillWidth: true; wrapMode: Text.Wrap; color: win.muted
                        visible: !!win.info.dmi && !win.info.color_backend && !win.settings.lighting && !win.settings.brightness && !win.settings.zone1_color
                        text: "Sin control de luz del teclado. Consulta las interfaces con nitrosensectl keyboard diagnose."
                    }
                    Repeater { model: win.controlKeys
                        delegate: Card {
                            id: controlCard
                            required property string modelData
                            property var cfg: win.settings[modelData] || ({})
                            Layout.fillWidth:true; implicitHeight: Math.max(84, row.implicitHeight+20)
                            RowLayout { id:row; anchors.fill: parent; anchors.margins:12
                                ColumnLayout { Layout.fillWidth:true
                                    Label { text:win.fieldName(controlCard.modelData); font.bold:true; wrapMode:Text.Wrap; Layout.fillWidth:true }
                                    Label { text: controlCard.cfg.reason || win.label(controlCard.modelData,controlCard.cfg.value||"0")
                                            color:win.muted; font.pixelSize:12; wrapMode:Text.Wrap; Layout.fillWidth:true }
                                }
                                ComboBox { id:pick; visible: controlCard.cfg.available && (controlCard.cfg.choices||[]).length>0
                                    Layout.preferredWidth: 180
                                    model:controlCard.cfg.choices || []; displayText: win.label(controlCard.modelData,currentText)
                                    delegate: ItemDelegate { required property string modelData; width:pick.width
                                        text:win.label(controlCard.modelData,modelData) }
                                    Component.onCompleted: currentIndex=Math.max(0,model.indexOf(controlCard.cfg.value)) }
                                TextField { id:customValue; visible:controlCard.cfg.available && !pick.visible
                                    placeholderText:controlCard.cfg.rgb ? "zones:… / effect:…" : (controlCard.modelData.endsWith("_color") ? "R G B (0–255)" : "0–"+controlCard.cfg.max); Layout.preferredWidth:165 }
                                Button { text:"Previsualizar"; enabled:controlCard.cfg.available
                                    onClicked:controller.plan(controlCard.modelData,pick.visible?pick.currentText:customValue.text.trim()) }
                            }
                        }
                    }
                    Label { visible: !Object.keys(win.settings).length; text:"Sin interfaces de control compatibles."; color:win.muted }
                    RowLayout { Layout.fillWidth:true; visible: !!win.settings.profile && win.settings.profile.available
                        TextField { id:presetName; placeholderText:"Nombre del perfil personal"; Layout.fillWidth:true }
                        Button { text:"Guardar modo actual"; enabled:presetName.text.trim().length>0
                                 onClicked:controller.savePreset(presetName.text,"profile",win.settings.profile.value) }
                    }
                    Button { text: "Restaurar estado guardado…"; onClicked:controller.restore() }
                    RowLayout {
                        Button { text: "Teclas persistentes en KDE…"; onClicked:controller.kdeSettings("kcm_access") }
                        Button { text: "Atajos en KDE…"; onClicked:controller.kdeSettings("kcm_keys") }
                    }
                    Label { text: "Importación de INI, reglas de sesión y perfiles de juegos disponibles en nitrosensectl."; color:win.muted; wrapMode:Text.Wrap; Layout.fillWidth:true }
                }
            }
        }
    }
}
