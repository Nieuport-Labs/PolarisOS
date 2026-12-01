# Copies an artwork without the empty paths that spaces leave behind (QtSvg warns about them).
function(polaris_copy_svg input output)
    file(READ "${input}" svg)
    set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${input}")
    string(REGEX REPLACE "<path transform=\"[^\"]*\" d=\"\"/>" "" svg "${svg}")
    file(CONFIGURE OUTPUT "${output}" CONTENT "${svg}" @ONLY)
endfunction()
