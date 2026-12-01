cmake_minimum_required(VERSION 3.22)
project(polaris-shell VERSION 0.1.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

find_package(Qt6 6.6 REQUIRED COMPONENTS Core Gui Qml Quick Network Svg)
find_package(LayerShellQt REQUIRED)
qt_standard_project_setup(REQUIRES 6.6)
include(GNUInstallDirs)
include(CTest)

set(POLARIS_BRANDING_DIR "${CMAKE_CURRENT_SOURCE_DIR}/../branding/out" CACHE PATH
    "Directory with the official PolarisOS artwork")

# --- branding resources -------------------------------------------------------
include(cmake/StripCredit.cmake)
set(branding_gen "${CMAKE_CURRENT_BINARY_DIR}/branding")
set(branding_files)
foreach(name midnight lagoon graphite)
    polaris_strip_credit("${POLARIS_BRANDING_DIR}/wallpaper-${name}.svg" "${branding_gen}/wallpaper-${name}.svg")
    list(APPEND branding_files "${branding_gen}/wallpaper-${name}.svg")
endforeach()
foreach(name logo-dark icon credit)
    polaris_copy_svg("${POLARIS_BRANDING_DIR}/${name}.svg" "${branding_gen}/${name}.svg")
    list(APPEND branding_files "${branding_gen}/${name}.svg")
endforeach()

# --- C++ ----------------------------------------------------------------------
qt_add_library(polaris_core STATIC
    src/config.cpp src/compositor.cpp src/display.cpp src/process.cpp src/apps.cpp
    src/parsers.cpp src/system.cpp src/qr.cpp src/art.cpp src/translator.cpp
    src/platform.cpp src/context.cpp)
target_include_directories(polaris_core PUBLIC src)
target_link_libraries(polaris_core PUBLIC Qt6::Core Qt6::Gui Qt6::Qml Qt6::Quick Qt6::Network Qt6::Svg)
target_compile_definitions(polaris_core PUBLIC POLARIS_VERSION="${PROJECT_VERSION}")
target_compile_options(polaris_core PRIVATE -Wall -Wextra)
qt_add_resources(polaris_core "polaris_branding" PREFIX "/branding" BASE "${branding_gen}" FILES ${branding_files})
qt_add_resources(polaris_core "polaris_i18n" PREFIX "/" FILES i18n/cs.json)

# --- QML ----------------------------------------------------------------------
file(GLOB qml_files RELATIVE "${CMAKE_CURRENT_SOURCE_DIR}" CONFIGURE_DEPENDS qml/*.qml qml/*.js)
foreach(file IN LISTS qml_files)
    get_filename_component(alias "${file}" NAME)
    set_source_files_properties("${file}" PROPERTIES QT_RESOURCE_ALIAS "${alias}")
endforeach()
set_source_files_properties(qml/Theme.qml qml/Ui.qml PROPERTIES QT_QML_SINGLETON_TYPE TRUE)
qt_add_library(polaris_ui STATIC)
qt_add_qml_module(polaris_ui URI Polaris VERSION 1.0 RESOURCE_PREFIX /qt/qml
    NO_CACHEGEN QML_FILES ${qml_files})
target_link_libraries(polaris_ui PUBLIC Qt6::Quick)

qt_add_executable(polaris-shell src/main.cpp src/screenshots.cpp)
target_link_libraries(polaris-shell PRIVATE polaris_core polaris_uiplugin)

# --- on-screen keyboard for applications --------------------------------------
qt_add_library(polaris_kbd STATIC keyboard/typer.cpp keyboard/session.cpp)
target_include_directories(polaris_kbd PUBLIC keyboard)
target_link_libraries(polaris_kbd PUBLIC polaris_core)
target_compile_options(polaris_kbd PRIVATE -Wall -Wextra)
set_source_files_properties(keyboard/Keyboard.qml PROPERTIES QT_RESOURCE_ALIAS Keyboard.qml)
qt_add_library(polaris_kbd_ui STATIC)
qt_add_qml_module(polaris_kbd_ui URI PolarisKeyboard VERSION 1.0 RESOURCE_PREFIX /qt/qml
    OUTPUT_DIRECTORY "${CMAKE_CURRENT_BINARY_DIR}/PolarisKeyboard"
    NO_CACHEGEN QML_FILES keyboard/Keyboard.qml)
target_link_libraries(polaris_kbd_ui PUBLIC Qt6::Quick)
qt_add_executable(polaris-keyboard keyboard/main.cpp)
target_link_libraries(polaris-keyboard PRIVATE polaris_kbd polaris_kbd_uiplugin LayerShellQt::Interface)

install(TARGETS polaris-shell polaris-keyboard RUNTIME DESTINATION ${CMAKE_INSTALL_BINDIR})
install(FILES data/polaris-shell.desktop DESTINATION ${CMAKE_INSTALL_DATADIR}/applications)
install(FILES "${POLARIS_BRANDING_DIR}/icon.svg" RENAME polaris-shell.svg
    DESTINATION ${CMAKE_INSTALL_DATADIR}/icons/hicolor/scalable/apps)
foreach(name midnight lagoon graphite)
    install(FILES "${branding_gen}/wallpaper-${name}.svg" DESTINATION ${CMAKE_INSTALL_DATADIR}/polaris/shell/wallpapers)
endforeach()

if(BUILD_TESTING)
    add_subdirectory(tests)
endif()
