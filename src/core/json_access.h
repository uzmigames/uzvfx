#pragma once

// Short names for reading a JSON value whose types are known, because a schema checked them. Where they
// are not known, a wrong type throws `std::bad_variant_access`.

#include "core/json.h"

namespace uzvfx::json {

inline const Value* Find(const Object& object, std::string_view key) {
    const auto found = object.find(key);
    return found == object.end() ? nullptr : &found->second;
}
inline const Object& AsObject(const Value& value) { return std::get<Object>(value.data); }
inline const Array& AsArray(const Value& value) { return std::get<Array>(value.data); }
inline const std::string& AsText(const Value& value) { return std::get<std::string>(value.data); }
inline double AsNumber(const Value& value) {
    return value.IsInt() ? static_cast<double>(std::get<int64_t>(value.data)) : std::get<double>(value.data);
}
/// The object at `key`; an empty one when it is not there.
inline const Object& Section(const Object& root, std::string_view key) {
    static const Object kEmpty;
    const Value* found = Find(root, key);
    return found ? AsObject(*found) : kEmpty;
}

}  // namespace uzvfx::json
