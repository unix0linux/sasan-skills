
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    id: root
    visible: true
    width: 1100; height: 700
    title: "ZAL Desk"
    property var data: ({})

    background: Rectangle { color: "#101418" }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 18
        spacing: 14

        Label {
            text: "ZAL OS"
            color: "#e8eef4"
            font.pixelSize: 26; font.bold: true
        }
        Label {
            objectName: "summary"
            text: root.data.summary || "no data"
            color: "#9fb3c8"
            font.pixelSize: 14
        }

        RowLayout {
            Layout.fillWidth: true; Layout.fillHeight: true; spacing: 14

            Frame {
                Layout.preferredWidth: 420; Layout.fillHeight: true
                background: Rectangle { color: "#161b22"; radius: 6 }
                ColumnLayout {
                    anchors.fill: parent; spacing: 6
                    Label { text: "Organs"; color: "#e8eef4"; font.bold: true }
                    ListView {
                        Layout.fillWidth: true; Layout.fillHeight: true
                        clip: true
                        model: root.data.organs || []
                        delegate: RowLayout {
                            width: ListView.view.width
                            Label {
                                text: modelData.state === "ACTIVE" ? "+" : "-"
                                color: modelData.state === "ACTIVE" ? "#3fb950" : "#f85149"
                                font.bold: true
                            }
                            Label { text: modelData.organ; color: "#e8eef4"
                                    Layout.preferredWidth: 90 }
                            Label { text: modelData.evidence; color: "#7d8590"
                                    font.pixelSize: 11; Layout.fillWidth: true
                                    elide: Text.ElideRight }
                        }
                    }
                }
            }

            Frame {
                Layout.fillWidth: true; Layout.fillHeight: true
                background: Rectangle { color: "#161b22"; radius: 6 }
                ColumnLayout {
                    anchors.fill: parent; spacing: 6
                    Label { text: "Missions"; color: "#e8eef4"; font.bold: true }
                    ListView {
                        objectName: "missions"
                        Layout.fillWidth: true; Layout.fillHeight: true
                        clip: true
                        model: root.data.missions || []
                        delegate: ColumnLayout {
                            width: ListView.view.width
                            spacing: 2
                            Label { text: modelData.goal || modelData.mission
                                    color: "#e8eef4"; font.pixelSize: 13
                                    Layout.fillWidth: true; elide: Text.ElideRight }
                            // Three stop states, not two. A request with no
                            // confirmation is its own state and the gap
                            // between them is information, not noise.
                            Label {
                                text: modelData.stop_requested_at && !modelData.stop_confirmed
                                      ? "stop requested \u2014 not yet confirmed by the runtime"
                                      : (modelData.terminal_kind || "running")
                                color: modelData.stop_requested_at && !modelData.stop_confirmed
                                       ? "#d29922" : "#7d8590"
                                font.pixelSize: 11
                            }
                            Label {
                                text: modelData.integrity !== "ok"
                                      ? "integrity: " + modelData.integrity : ""
                                visible: modelData.integrity !== "ok"
                                color: "#f85149"; font.pixelSize: 11
                            }
                            Label { text: modelData.evidence_grade; color: "#58a6ff"
                                    font.pixelSize: 11 }
                        }
                    }
                }
            }
        }
    }
}
