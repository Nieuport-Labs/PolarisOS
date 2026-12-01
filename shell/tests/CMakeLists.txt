find_package(Qt6 REQUIRED COMPONENTS Test)

function(polaris_test name)
    qt_add_executable(${name} ${name}.cpp ${ARGN})
    target_link_libraries(${name} PRIVATE polaris_core Qt6::Test)
    target_compile_definitions(${name} PRIVATE SOURCE_DIR="${PROJECT_SOURCE_DIR}")
    add_test(NAME ${name} COMMAND ${name})
    set_tests_properties(${name} PROPERTIES
        ENVIRONMENT "QT_QPA_PLATFORM=offscreen;QT_QUICK_BACKEND=software" TIMEOUT 600)
endfunction()

polaris_test(tst_config)
polaris_test(tst_ipc fakecompositor.h)
polaris_test(tst_apps)
polaris_test(tst_system)
polaris_test(tst_i18n)
polaris_test(tst_ui fakecompositor.h)
# the interface test walks every screen in many sizes
set_tests_properties(tst_ui PROPERTIES TIMEOUT 1500)
target_link_libraries(tst_ui PRIVATE polaris_uiplugin)
polaris_test(tst_keyboard fakecompositor.h)
target_link_libraries(tst_keyboard PRIVATE polaris_kbd polaris_kbd_uiplugin)
